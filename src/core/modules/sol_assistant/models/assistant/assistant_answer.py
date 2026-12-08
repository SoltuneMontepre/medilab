import time
from types import SimpleNamespace
from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_assistant.constants.assistant import MAX_OUTPUT_TOKENS, ROLE_PERSON
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ANSWER, MODEL_ASSISTANT_USAGE
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_assistant.services.bedrock_client import (
    REASON_TIMED_OUT,
    UNREADABLE_ARGUMENTS,
    AssistantUnavailable,
    BedrockClient,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_answer as AssistantAnswerBase
else:
    AssistantAnswerBase = object

# The operation the model answers through, so its answer has the asked shape.
ANSWER_OPERATION = "answer.give"
# Why no answer is given when Bedrock was not the reason.
REASON_LIMIT = "daily limit reached"
REASON_UNREADABLE = "unreadable answer"
NO_USAGE = {"input": 0, "cache_read": 0, "cache_write": 0, "output": 0}


# Câu Trả Lời Của Trợ Lý: one answer of the assistant's model as JSON, which another module asks for outside a
# conversation through the environment, so it needs no dependency on the Assistant.
class AssistantAnswer(models.AbstractModel, AssistantAnswerBase):
    _name = MODEL_ASSISTANT_ANSWER
    _description = "Assistant Answer"

    @api.model
    def _available(self) -> bool:
        """Whether the assistant's model can be asked: its key and region are set."""
        return BedrockClient.configured()

    @api.model
    def _client(self):
        """The client of the model named in the settings; tests replace it."""
        return BedrockClient(self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_model"))

    @api.model
    def _structured(self, system, text, schema, timeout, max_tokens=MAX_OUTPUT_TOKENS) -> tuple[dict | None, str]:
        """The model's answer to a text as JSON of the schema, with why there is none: a short reason that holds
        neither the key nor what was sent. The call takes at most timeout seconds, and its tokens count on the
        laboratory's daily limit, which refuses it once reached."""
        today = limits.daily_limits(self.env)
        _person, laboratory = self.env[MODEL_ASSISTANT_USAGE]._used(today.day, self.env.uid)
        if today.laboratory and laboratory >= today.laboratory:
            return None, REASON_LIMIT
        answer = SimpleNamespace(name=ANSWER_OPERATION, description="Give the answer.", input_schema=schema)
        messages = [{"role": ROLE_PERSON, "content": [{"text": text}]}]
        deadline = time.monotonic() + timeout
        arguments, usage = None, NO_USAGE
        try:
            events = self._client().converse_stream(
                system, messages, [answer], timeout, must_call=True, max_tokens=max_tokens
            )
            for event in events:
                if "call" in event and arguments is None:
                    arguments = event["call"]["arguments"]
                elif "usage" in event:
                    usage = {**NO_USAGE, **event["usage"]}
                if time.monotonic() >= deadline:
                    return None, REASON_TIMED_OUT
        except AssistantUnavailable as error:
            return None, str(error)
        limits.count(self.env, today.day, limits.counted(usage))
        if not isinstance(arguments, dict) or UNREADABLE_ARGUMENTS in arguments:
            return None, REASON_UNREADABLE
        return arguments, ""
