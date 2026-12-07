"""Calls of Amazon Bedrock's Converse API with the laboratory's Bedrock API key. The key is sent as the bearer token of
these calls only, and never kept on a record, written to a log or given in an error."""

import logging
import os
import re
from collections.abc import Iterator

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
)

SERVICE = "bedrock-runtime"
CACHE_POINT = {"cachePoint": {"type": "default"}}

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


class BedrockClient:
    """The Converse API of the model named in the settings."""

    def __init__(self, model):
        self.model = model

    @staticmethod
    def configured():
        """Whether the key and the region are both set; the assistant is off while one is missing."""
        return bool(os.environ.get(API_KEY_VARIABLE)) and bool(os.environ.get(REGION_VARIABLE))

    def converse(self, system, messages, tools, timeout):
        """The model's whole answer: its message, why it stopped and the tokens it used."""
        return self._send("converse", self._request(system, messages, tools), timeout)

    def converse_stream(self, system, messages, tools, timeout) -> Iterator[dict]:
        """The model's answer as Bedrock streams it, event by event."""
        response = self._send("converse_stream", self._request(system, messages, tools), timeout)
        try:
            yield from response["stream"]
        except ClientError as error:
            raise unavailable(error) from None
        except BotoCoreError as error:
            raise unavailable(error) from None

    def _request(self, system, messages, tools):
        # The instructions and the operations end with a cache checkpoint, so the later turns of a conversation reuse
        # them.
        request = {
            "modelId": self.model,
            "system": [{"text": system}, CACHE_POINT],
            "messages": messages,
            "inferenceConfig": {"maxTokens": MAX_OUTPUT_TOKENS},
        }
        if tools:
            request["toolConfig"] = {"tools": [*({"toolSpec": tool} for tool in tools), CACHE_POINT]}
        return request

    def _send(self, operation, request, timeout):
        """The one call that reaches Bedrock; tests replace it."""
        key, region = os.environ.get(API_KEY_VARIABLE), os.environ.get(REGION_VARIABLE)
        if not (key and region):
            raise AssistantUnavailable(REASON_NOT_SET_UP)
        session = Session()
        session.register_component("token_provider", StaticToken(key))
        config = Config(
            signature_version="bearer",
            connect_timeout=min(CONNECT_SECONDS, timeout),
            read_timeout=timeout,
            retries={"total_max_attempts": 1},
        )
        try:
            client = session.create_client(SERVICE, region_name=region, config=config)
            return getattr(client, operation)(**request)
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
