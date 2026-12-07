"""A turn answers one message of the person: it gives the model the conversation and the operations of the mode, runs
the operations the model calls and streams the answer. No database transaction is open while the model answers."""

import json
import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from odoo import api, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.sol_assistant.constants.assistant import (
    CALL_SECONDS,
    IMAGE_BYTES,
    IMAGE_FORMATS,
    IMAGES_PER_MESSAGE,
    IMAGES_PER_TURN,
    MESSAGE_LENGTH,
    ROLE_ASSISTANT,
    ROLE_OPERATION,
    ROLE_PERSON,
    TURN_ROUNDS,
    TURN_SECONDS,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_CONVERSATION, MODEL_ASSISTANT_MESSAGE
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.operations.plan import PLAN_UPDATE
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_assistant.services.bedrock_client import (
    REASON_BUSY,
    REASON_NOT_SET_UP,
    REASON_REFUSED,
    REASON_TIMED_OUT,
    REASON_UNREACHABLE,
    AssistantUnavailable,
    BedrockClient,
)
from odoo.addons.sol_assistant.services.instructions import instructions
from odoo.addons.sol_assistant.services.operations import OperationRefused, declared_operations
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ATTACHMENT, MODEL_RES_CONFIG_SETTINGS

_logger = logging.getLogger(__name__)

STOP_TOOL_USE = "tool_use"
STATUS_ERROR = "error"


class TurnRefused(Exception):
    """A message the turn does not send, such as one past a daily limit; the message is in the person's language."""


def unavailable_message(env, error):
    """Why the assistant did not answer, in a short phrase of the person's language."""
    reasons = {
        REASON_NOT_SET_UP: env._("it is not set up"),
        REASON_TIMED_OUT: env._("Bedrock took too long to answer"),
        REASON_UNREACHABLE: env._("Bedrock cannot be reached"),
        REASON_BUSY: env._("Bedrock is busy, try again shortly"),
        REASON_REFUSED: env._("Bedrock refused the request"),
    }
    return env._("The model is unavailable: %s.", reasons.get(error.reason, env._("Bedrock failed")))


def tool_name(name):
    """An operation's name as Bedrock takes a tool's name, which has no dots: task.list becomes task_list."""
    return name.replace(".", "_")


def as_json(value):
    """A handler's answer as plain JSON, with dates and other values as text."""
    return json.loads(json.dumps(value, default=str))


class Turn:
    """One message of the person and the assistant's answer to it."""

    def __init__(self, registry, uid, context, conversation_id, text, images=(), client=None):
        self.registry = registry
        self.uid = uid
        self.context = dict(context)
        self.conversation_id = conversation_id
        self.text = text
        # The images added to the message, as (file name, content) pairs.
        self.images = list(images)
        self.client = client
        self.deadline = time.monotonic() + TURN_SECONDS

    @contextmanager
    def environment(self, commit=True):
        """The person's environment in a transaction of its own, committed at the end, or rolled back."""
        with self.registry.cursor() as cr:
            try:
                yield api.Environment(cr, self.uid, self.context)
            finally:
                if not commit:
                    cr.rollback()

    def conversation(self, env):
        conversation = env[MODEL_ASSISTANT_CONVERSATION].search([("id", "=", self.conversation_id)], limit=1)
        if not conversation:
            raise TurnRefused(env._("This conversation was not found."))
        return conversation

    def messages(self, env):
        # sudo: a person reads their messages but only the turn writes them, after it found the conversation as theirs.
        return env[MODEL_ASSISTANT_MESSAGE].sudo()

    def start(self):
        """Check the limits and keep the person's message, before anything is sent."""
        with self.environment() as env:
            text = (self.text or "").strip()
            if not text and not self.images:
                raise TurnRefused(env._("Write a message first."))
            if len(text) > MESSAGE_LENGTH:
                raise TurnRefused(env._("A message holds at most %s characters.", MESSAGE_LENGTH))
            images = self.checked_images(env)
            conversation = self.conversation(env)
            if refusal := limits.refusal(env):
                raise TurnRefused(refusal)
            if self.client is None:
                if not BedrockClient.configured():
                    raise AssistantUnavailable(REASON_NOT_SET_UP)
                self.client = BedrockClient(env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_model"))
            conversation._title_from(text or env._("Image"))
            conversation.last_used_at = fields.Datetime.now()
            message = self.messages(env).create({"conversation_id": conversation.id, "role": ROLE_PERSON, "text": text})
            if images:
                # sudo: the images are attached to the message, which only the turn writes.
                message.image_ids = (
                    env[MODEL_IR_ATTACHMENT]
                    .sudo()
                    .create(
                        [
                            {
                                "name": name,
                                "raw": raw,
                                "mimetype": mimetype,
                                "res_model": message._name,
                                "res_id": message.id,
                            }
                            for name, raw, mimetype in images
                        ]
                    )
                )
            self.mode = conversation.mode
            self.system = instructions(env, conversation.mode)
            self.tools = [
                {
                    "name": tool_name(name),
                    "description": operation.description,
                    "inputSchema": {"json": operation.input_schema},
                }
                for name, operation in self.offered(env).items()
            ]

    def checked_images(self, env):
        """The message's images as (file name, content, type), refused when there are too many, of another type or too
        large. The type is read from the content, not from the name."""
        if len(self.images) > IMAGES_PER_MESSAGE:
            raise TurnRefused(env._("A message holds at most %s images.", IMAGES_PER_MESSAGE))
        checked = []
        for name, raw in self.images:
            mimetype = guess_mimetype(raw)
            if mimetype not in IMAGE_FORMATS:
                raise TurnRefused(env._("%s is not a PNG, JPEG, GIF or WebP image.", name))
            if len(raw) > IMAGE_BYTES:
                raise TurnRefused(
                    env._("%(name)s is larger than %(size)s MB.", name=name, size=IMAGE_BYTES / 1_000_000)
                )
            checked.append((name, raw, mimetype))
        return checked

    def offered(self, env):
        """The operations the model is given in the conversation's mode: only reads, while changes come later."""
        return {name: operation for name, operation in declared_operations().items() if not operation.changes}

    def history(self):
        """The conversation as Bedrock reads it: alternating messages of the person and the assistant."""
        with self.environment(commit=False) as env:
            stored = self.messages(env).search([("conversation_id", "=", self.conversation(env).id)])
            # Only the latest images are given again; an older one is named instead.
            sent = set(sorted(stored.image_ids.ids)[-IMAGES_PER_TURN:])
            records = [(m.role, m.text, m.calls, m.answers, self.image_blocks(env, m, sent)) for m in stored]
        answered = {answer["toolUseId"] for *_rest, answers, _images in records for answer in answers or ()}
        history = []
        for role, text, calls, answers, images in records:
            content = []
            if role == ROLE_OPERATION:
                content = [{"toolResult": answer} for answer in answers or ()]
            else:
                content = images + ([{"text": text}] if text else [])
                if role == ROLE_ASSISTANT:
                    # A call left without an answer, such as at the end of a stopped turn, is not given again.
                    content += [{"toolUse": call} for call in calls or () if call["toolUseId"] in answered]
            if not content:
                continue
            bedrock_role = "assistant" if role == ROLE_ASSISTANT else "user"
            if history and history[-1]["role"] == bedrock_role:
                history[-1]["content"].extend(content)
            else:
                history.append({"role": bedrock_role, "content": content})
        return history

    @staticmethod
    def image_blocks(env, message, sent):
        """The message's images as Bedrock's image blocks, or a short note for an image no longer given."""
        blocks = []
        for image in message.image_ids.sorted("id"):
            if image.id in sent:
                blocks.append(
                    {"image": {"format": IMAGE_FORMATS[image.mimetype], "source": {"bytes": image.raw.content}}}
                )
            else:
                blocks.append({"text": env._("(An earlier image, %s, is no longer shown.)", image.name)})
        return blocks

    def left(self):
        return self.deadline - time.monotonic()

    def run(self) -> Iterator[dict]:
        """The turn's events: the answer's text as it is written, the operations it runs, an error, and its end."""
        try:
            self.start()
        except TurnRefused as refused:
            yield {"type": "error", "message": str(refused)}
            return
        except AssistantUnavailable as error:
            with self.environment(commit=False) as env:
                yield {"type": "error", "message": unavailable_message(env, error)}
            return
        stopped = True
        try:
            for _round in range(TURN_ROUNDS):
                if self.left() <= 0:
                    break
                answer = yield from self.ask()
                if answer is None:
                    break
                if answer["stop"] != STOP_TOOL_USE or not answer["calls"]:
                    stopped = False
                    break
                yield from self.call(answer["calls"])
        except AssistantUnavailable as error:
            with self.environment(commit=False) as env:
                _logger.info("The assistant was unavailable: %s", error)
                yield {"type": "error", "message": unavailable_message(env, error)}
            return
        if stopped:
            with self.environment() as env:
                note = env._("I stopped here, because the answer took too long. Ask me to go on.")
                self.messages(env).create(
                    {"conversation_id": self.conversation(env).id, "role": ROLE_ASSISTANT, "text": note}
                )
            yield {"type": "text", "text": f"\n\n{note}"}
        with self.environment(commit=False) as env:
            yield {"type": "done", "usage": limits.usage(env)}

    def ask(self):
        """One call of the model, streamed; keeps its message and the tokens it used. None once the turn's time ran
        out while it answered."""
        history = self.history()
        timeout = max(1, min(CALL_SECONDS, int(self.left())))
        text, calls, block, stop, usage = [], [], None, None, {}
        for event in self.client.converse_stream(self.system, history, self.tools, timeout):
            if "contentBlockStart" in event:
                start = event["contentBlockStart"].get("start", {})
                if "toolUse" in start:
                    block = {**start["toolUse"], "input": ""}
            elif "contentBlockDelta" in event:
                delta = event["contentBlockDelta"]["delta"]
                if "text" in delta:
                    text.append(delta["text"])
                    yield {"type": "text", "text": delta["text"]}
                elif "toolUse" in delta and block is not None:
                    block["input"] += delta["toolUse"].get("input", "")
            elif "contentBlockStop" in event and block is not None:
                calls.append(block)
                block = None
            elif "messageStop" in event:
                stop = event["messageStop"].get("stopReason")
            elif "metadata" in event:
                usage = event["metadata"].get("usage", {})
            if self.left() <= 0:
                stop = None
                break
        for call in calls:
            call["input"] = self.parsed(call["input"])
        input_tokens = (
            usage.get("inputTokens", 0) + usage.get("cacheReadInputTokens", 0) + usage.get("cacheWriteInputTokens", 0)
        )
        output_tokens = usage.get("outputTokens", 0)
        with self.environment() as env:
            self.messages(env).create(
                {
                    "conversation_id": self.conversation(env).id,
                    "role": ROLE_ASSISTANT,
                    "text": "".join(text),
                    "calls": calls or False,
                    "input_tokens": input_tokens,
                    "output_tokens": output_tokens,
                }
            )
            limits.count(env, input_tokens + output_tokens)
        if stop is None:
            return None
        return {"stop": stop, "calls": calls}

    @staticmethod
    def parsed(arguments):
        try:
            return json.loads(arguments) if arguments else {}
        except ValueError:
            return {"__unreadable__": arguments}

    def call(self, calls):
        """Run the model's calls, each in its own transaction, and keep their answers."""
        answers = []
        for call in calls:
            name = self.operation_name(call["name"])
            # The plan is shown as a checklist, not as a step of its own.
            planning = name == PLAN_UPDATE
            if not planning:
                yield {"type": "operation", "name": name, "state": "running"}
            with self.environment(commit=False) as env:
                content, failed = self.answer(env, name, call["input"])
            answers.append(
                {
                    "toolUseId": call["toolUseId"],
                    "content": [{"json": content}],
                    **({"status": STATUS_ERROR} if failed else {}),
                }
            )
            if planning and not failed:
                yield {"type": "plan", "steps": content["data"]["steps"]}
            elif not planning:
                yield {"type": "operation", "name": name, "state": "refused" if failed else "done"}
        with self.environment() as env:
            self.messages(env).create(
                {"conversation_id": self.conversation(env).id, "role": ROLE_OPERATION, "answers": answers}
            )

    @staticmethod
    def operation_name(called):
        """The operation the model called by its tool name; the called name when no operation has it."""
        return next((name for name in declared_operations() if tool_name(name) == called), called)

    def answer(self, env, name, arguments):
        """The answer of one call, and whether it was refused. Only a read runs; its transaction is rolled back, so
        it writes nothing whatever it does."""
        operation = declared_operations().get(name)
        if operation is None or name not in self.offered(env):
            return {"refused": env._("There is no operation %s.", name)}, True
        try:
            if operation.tier_for(env, arguments) != TIER_READ:
                return {"refused": env._("This conversation is in Read only, so nothing is changed.")}, True
            return {"data": as_json(operation.run(env, arguments))}, False
        except (OperationRefused, UserError, AccessError, ValidationError) as refused:
            return {"refused": str(refused.args[0] if refused.args else refused)}, True
        except Exception:
            error_id = uuid.uuid4().hex[:8]
            _logger.exception("Assistant operation %s failed, error %s", name, error_id)
            return {"refused": env._("The operation failed, error %s.", error_id)}, True
