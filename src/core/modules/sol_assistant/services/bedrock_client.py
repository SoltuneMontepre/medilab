"""Calls of Amazon Bedrock's ConverseStream API with the laboratory's Bedrock API key. The key is sent as the bearer
token of these calls only, and never kept on a record, written to a log or given in an error.

This is the only place that knows Bedrock's shapes. The turn gives the conversation in the assistant's own shape and
gets back its own events:

- A message is {"role": "person" | "assistant" | "operation", "content": [block, ...]}, and a block is one of
  {"text": str}, {"image": {"format": str, "bytes": bytes}}, {"call": call}, {"answer": answer} or
  {"cache_point": True}.
- A call is {"id", "operation", "arguments"}; an answer is {"id", "operation"} with "data" or "refused", and a
  "note" for the model when the change it asked for is shown to the person instead of made.
- The stream's events are {"text": str}, {"call": call}, {"stop": STOP_CALLS or another reason} and
  {"usage": {"input", "cache_read", "cache_write", "output"}}."""

import hashlib
import json
import logging
import math
import os
import re
import threading
from collections.abc import Iterator
from typing import Protocol, cast

from botocore.config import Config
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
)
from botocore.session import Session
from botocore.tokens import FrozenAuthToken

from odoo.addons.sol_assistant.constants.assistant import (
    API_KEY_VARIABLE,
    CONNECT_SECONDS,
    MAX_OUTPUT_TOKENS,
    REGION_VARIABLE,
    ROLE_ASSISTANT,
)

SERVICE = "bedrock-runtime"
CACHE_POINT = {"cachePoint": {"type": "default"}}
# Why the model stopped when it called operations.
STOP_CALLS = "calls"
BEDROCK_STOP_CALLS = "tool_use"
# A client's read timeout is rounded up to a multiple of this many seconds, so a few clients serve every timeout.
TIMEOUT_STEP = 10

# Short reasons the assistant gives when Bedrock does not answer; the turn words them in the person's language.
REASON_NOT_SET_UP = "not_set_up"
REASON_TIMED_OUT = "timed_out"
REASON_UNREACHABLE = "unreachable"
REASON_BUSY = "busy"
REASON_REFUSED = "refused"
REASON_FAILED = "failed"
# Bedrock's error codes by the reason they give.
BUSY_CODES = {"ThrottlingException", "ServiceUnavailableException", "ModelNotReadyException"}
REFUSED_CODES = {
    "AccessDeniedException",
    "ValidationException",
    "UnrecognizedClientException",
    "ResourceNotFoundException",
}
TIMEOUT_CODES = {"ModelTimeoutException"}

# The key under which a call's arguments that are not JSON are kept as the model wrote them.
UNREADABLE_ARGUMENTS = "__unreadable__"

BEARER = re.compile(r"Bearer [^'\",\s}]+")


class RedactBearer(logging.Filter):
    """botocore's debug log of a request holds its headers; the bearer token in them is masked."""

    def filter(self, record):
        message = record.getMessage()
        if "Bearer " in message:
            record.msg, record.args = BEARER.sub("Bearer ***", message), ()
        return True


logging.getLogger("botocore.endpoint").addFilter(RedactBearer())


class AssistantUnavailable(Exception):
    """Bedrock did not answer. It holds one of the short reasons and Bedrock's error code, never the key or what was
    sent."""

    def __init__(self, reason, code=None):
        super().__init__(reason if code is None else f"{reason} ({code})")
        self.reason = reason
        self.code = code


class StaticToken:
    """The token provider of the client's own botocore session: the key it was given, for Bedrock only."""

    def __init__(self, key):
        self._token = FrozenAuthToken(key)

    def load_token(self, **kwargs):
        return self._token


class ConverseClient(Protocol):
    """The call of Bedrock's runtime client that the assistant makes."""

    def converse_stream(self, **request) -> dict: ...


# One botocore session per key and one client per key, region and read timeout, for the life of the process: a
# session loads Bedrock's service description once, and a client keeps its TLS connections open between calls.
_sessions: dict[str, Session] = {}
_clients: dict[tuple[str, str, int], ConverseClient] = {}
_clients_lock = threading.Lock()


def bedrock_runtime(key, region, timeout):
    """The process's client for the key and region, whose read timeout is at least the timeout."""
    read_timeout = TIMEOUT_STEP * math.ceil(timeout / TIMEOUT_STEP)
    key_id = hashlib.sha256(key.encode()).hexdigest()
    with _clients_lock:
        client = _clients.get((key_id, region, read_timeout))
        if client is None:
            session = _sessions.get(key_id)
            if session is None:
                session = _sessions[key_id] = Session()
                session.register_component("token_provider", StaticToken(key))
            config = Config(
                signature_version="bearer",
                connect_timeout=CONNECT_SECONDS,
                read_timeout=read_timeout,
                retries={"total_max_attempts": 1},
            )
            # botocore makes the client's operations at run time from Bedrock's service description.
            client = _clients[key_id, region, read_timeout] = cast(
                "ConverseClient", session.create_client(SERVICE, region_name=region, config=config)
            )
    return client


def tool_name(operation):
    """An operation's name as Bedrock takes a tool's name, which has no dots: task.list becomes task_list."""
    return operation.replace(".", "_")


def bedrock_block(block):
    """One block of a message as Bedrock reads it."""
    if "text" in block:
        return {"text": block["text"]}
    if "image" in block:
        image = block["image"]
        return {"image": {"format": image["format"], "source": {"bytes": image["bytes"]}}}
    if "call" in block:
        call = block["call"]
        return {"toolUse": {"toolUseId": call["id"], "name": tool_name(call["operation"]), "input": call["arguments"]}}
    if "answer" in block:
        answer = block["answer"]
        refused = "refused" in answer
        content = {key: answer[key] for key in ("refused", "data", "note") if key in answer}
        return {
            "toolResult": {
                "toolUseId": answer["id"],
                "content": [{"json": content}],
                **({"status": "error"} if refused else {}),
            }
        }
    return dict(CACHE_POINT)


def system_blocks(system):
    """The system prompt as Bedrock takes it, with its cache points."""
    if isinstance(system, str):
        return [{"text": system}]
    return [CACHE_POINT if block.get("cache_point") else {"text": block["text"]} for block in system]


def bedrock_messages(messages):
    """The conversation as Bedrock reads it: alternating messages of the user, which are the person's and the
    operations' answers, and of the assistant."""
    converted = []
    for message in messages:
        content = [bedrock_block(block) for block in message["content"]]
        if not content:
            continue
        role = "assistant" if message["role"] == ROLE_ASSISTANT else "user"
        if converted and converted[-1]["role"] == role:
            converted[-1]["content"].extend(content)
        else:
            converted.append({"role": role, "content": content})
    return converted


def parsed_arguments(arguments):
    """A call's arguments as the model wrote them; arguments that are not JSON are kept so the call is refused."""
    try:
        return json.loads(arguments) if arguments else {}
    except ValueError:
        return {UNREADABLE_ARGUMENTS: arguments}


class BedrockClient:
    """The Converse API of the model named in the settings."""

    def __init__(self, model):
        self.model = model

    @staticmethod
    def configured():
        """Whether the key and the region are both set; the assistant is off while one is missing."""
        return bool(os.environ.get(API_KEY_VARIABLE)) and bool(os.environ.get(REGION_VARIABLE))

    def converse_stream(
        self, system, messages, operations, timeout, must_call=False, max_tokens=MAX_OUTPUT_TOKENS
    ) -> Iterator[dict]:
        """The model's answer to the conversation, as the assistant's own events; the system prompt is a text or a list
        of {"text": str} and {"cache_point": True} blocks, and operations are the AssistantOperation the model may
        call. With `must_call` the model answers only by calling one of them, and `max_tokens` is the longest answer
        it writes."""
        operation_by_tool = {tool_name(operation.name): operation.name for operation in operations}
        request = {
            "modelId": self.model,
            "system": system_blocks(system),
            "messages": bedrock_messages(messages),
            "inferenceConfig": {"maxTokens": max_tokens},
        }
        if operations:
            tool_config: dict = {
                "tools": [
                    {
                        "toolSpec": {
                            "name": tool_name(operation.name),
                            "description": operation.description,
                            "inputSchema": {"json": operation.input_schema},
                        }
                    }
                    for operation in operations
                ]
            }
            if must_call:
                tool_config["toolChoice"] = {"any": {}}
            request["toolConfig"] = tool_config
        response = self._send(request, timeout)
        call: dict = {}
        try:
            for event in response["stream"]:
                if "contentBlockStart" in event:
                    start = event["contentBlockStart"].get("start", {})
                    if "toolUse" in start:
                        tool = start["toolUse"]
                        call = {
                            "id": tool["toolUseId"],
                            "operation": operation_by_tool.get(tool["name"], tool["name"]),
                            "arguments": "",
                        }
                elif "contentBlockDelta" in event:
                    delta = event["contentBlockDelta"]["delta"]
                    if "text" in delta:
                        yield {"text": delta["text"]}
                    elif "toolUse" in delta and call:
                        call["arguments"] += delta["toolUse"].get("input", "")
                elif "contentBlockStop" in event and call:
                    yield {"call": {**call, "arguments": parsed_arguments(call["arguments"])}}
                    call = {}
                elif "messageStop" in event:
                    reason = event["messageStop"].get("stopReason")
                    yield {"stop": STOP_CALLS if reason == BEDROCK_STOP_CALLS else reason}
                elif "metadata" in event:
                    usage = event["metadata"].get("usage", {})
                    yield {
                        "usage": {
                            "input": usage.get("inputTokens", 0),
                            "cache_read": usage.get("cacheReadInputTokens", 0),
                            "cache_write": usage.get("cacheWriteInputTokens", 0),
                            "output": usage.get("outputTokens", 0),
                        }
                    }
        except (ClientError, BotoCoreError) as error:
            raise unavailable(error) from None

    def _send(self, request, timeout):
        """The one call that reaches Bedrock; tests replace it."""
        key, region = os.environ.get(API_KEY_VARIABLE), os.environ.get(REGION_VARIABLE)
        if not (key and region):
            raise AssistantUnavailable(REASON_NOT_SET_UP)
        try:
            return bedrock_runtime(key, region, timeout).converse_stream(**request)
        except (ClientError, BotoCoreError) as error:
            raise unavailable(error) from None


def unavailable(error):
    """The reason Bedrock did not answer, from its error, without its message."""
    if isinstance(error, ClientError):
        code = error.response.get("Error", {}).get("Code", "")
        if code in BUSY_CODES:
            return AssistantUnavailable(REASON_BUSY, code)
        if code in REFUSED_CODES:
            return AssistantUnavailable(REASON_REFUSED, code)
        if code in TIMEOUT_CODES:
            return AssistantUnavailable(REASON_TIMED_OUT, code)
        return AssistantUnavailable(REASON_FAILED, code or None)
    if isinstance(error, (ReadTimeoutError, ConnectTimeoutError)):
        return AssistantUnavailable(REASON_TIMED_OUT)
    if isinstance(error, EndpointConnectionError):
        return AssistantUnavailable(REASON_UNREACHABLE)
    return AssistantUnavailable(REASON_FAILED, type(error).__name__)
