"""The calls of a turn's stages besides Act, each on its own model, a setting: Understand reads the person's message
before the guide is chosen, and the reviewer checks a help answer before it is shown. A stage whose call fails is made
once more on the Act model. Each call is logged with its stage, model, tokens and time, never its text."""

import json
import logging
import re
import time
from dataclasses import dataclass

from botocore.exceptions import BotoCoreError, ClientError

from odoo.addons.sol_assistant.constants.assistant import REVIEW_SECONDS, UNDERSTAND_SECONDS
from odoo.addons.sol_assistant.services.bedrock_client import AssistantUnavailable
from odoo.addons.sol_assistant.services.guide.index import core, guide_text
from odoo.addons.sol_assistant.services.parts import review, understand
from odoo.addons.sol_assistant.services.parts.shape import lines_of, split_sentences
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS

_logger = logging.getLogger(__name__)

STAGE_UNDERSTAND = "understand"
STAGE_ACT = "act"
STAGE_VERIFY = "verify"
# The request fields only Amazon Nova takes, left out when a stage falls back to another model.
NOVA = "amazon.nova"
NOVA_FIELDS = ("additionalModelRequestFields",)


@dataclass(frozen=True)
class Models:
    """The model of each stage, as the settings name them."""

    understand: str
    act: str
    verify: str


def models(env):
    settings = env[MODEL_RES_CONFIG_SETTINGS]
    return Models(
        understand=settings._get_parameter("assistant_understand_model"),
        act=settings._get_parameter("assistant_model"),
        verify=settings._get_parameter("assistant_verify_model"),
    )


def log_call(stage, model, usage, started):
    """Keep a stage's tokens and time, never its text."""
    _logger.info(
        "Assistant stage %s on %s: %s input and %s output tokens in %.1f s",
        stage,
        model,
        usage.get("inputTokens", usage.get("input", 0)),
        usage.get("outputTokens", usage.get("output", 0)),
        time.monotonic() - started,
    )


class StageClient:
    """Bedrock for one stage: it sends through the turn's client, notes whether the call failed, and logs each call."""

    def __init__(self, sender, stage):
        self.sender = sender
        self.stage = stage
        self.failed = False

    def _send(self, request, timeout):
        if NOVA not in request["modelId"]:
            request = {key: value for key, value in request.items() if key not in NOVA_FIELDS}
        started = time.monotonic()
        try:
            response = self.sender._send(request, timeout)
        except AssistantUnavailable as error:
            self.failed = True
            _logger.info("Assistant stage %s on %s failed: %s", self.stage, request["modelId"], error)
            raise
        return {**response, "stream": self.logged(request["modelId"], response["stream"], started)}

    def logged(self, model, stream, started):
        usage = {}
        try:
            for event in stream:
                usage = event.get("metadata", {}).get("usage", usage)
                yield event
        except (ClientError, BotoCoreError):
            self.failed = True
            raise
        finally:
            log_call(self.stage, model, usage, started)


def on_models(chosen, act):
    """The models a stage tries in order: its own, then the Act model when it differs."""
    return [chosen] if chosen == act else [chosen, act]


def understood(sender, chosen, message, candidates, context, deadline):
    """The understanding of the person's message, or None when no model gave one."""
    for model in on_models(chosen.understand, chosen.act):
        timeout = min(UNDERSTAND_SECONDS, int(deadline - time.monotonic()))
        if timeout < 1:
            return None
        found = understand.understand(
            StageClient(sender, STAGE_UNDERSTAND), model, message, candidates, context, timeout
        )
        if found is not None:
            return found
        if model != chosen.act:
            _logger.info(
                "Assistant stage %s gave nothing on %s: falling back to the Act model", STAGE_UNDERSTAND, model
            )
    return None


def sources(guide, history):
    """What a help answer may say, as the reviewer is given it: the guide's core and parts the turn was given, and the
    answers of the operations in the conversation the model was given."""
    found = [{"id": "core", "text": core()[0]}]
    found += [
        {"id": part["id"], "text": guide_text(part["file"])} for part in [*guide.role_parts(), *guide.area_parts()]
    ]
    for message in history.messages:
        for block in message["content"]:
            if "answer" in block:
                answer = block["answer"]
                found.append({"id": str(answer.get("id", "")), "text": json.dumps(answer, ensure_ascii=False)})
    return found


def unsupported(sender, chosen, text, given, deadline):
    """The sentences of a help answer that no source supports, as the reviewer finds them; none when no model could
    check it."""
    for model in on_models(chosen.verify, chosen.act):
        timeout = min(REVIEW_SECONDS, int(deadline - time.monotonic()))
        if timeout < 1:
            return []
        client = StageClient(sender, STAGE_VERIFY)
        found = review.review(client, model, text, given, timeout)
        if not client.failed:
            return [failure.sentence for failure in found]
        if model != chosen.act:
            _logger.info("Assistant stage %s failed on %s: falling back to the Act model", STAGE_VERIFY, model)
    return []


def left_out(text, sentences):
    """The text without the given sentences; a list item left empty goes with them."""
    dropped = set(sentences)
    kept = []
    for line in lines_of(text):
        body = " ".join(sentence for sentence in split_sentences(line.body) if sentence not in dropped)
        if body or not (line.mark or line.body.strip()):
            kept.append(line.mark + body if body else "")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
