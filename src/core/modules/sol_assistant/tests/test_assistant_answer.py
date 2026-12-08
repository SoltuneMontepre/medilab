from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ANSWER, MODEL_ASSISTANT_USAGE
from odoo.addons.sol_assistant.constants.settings import LABORATORY_LIMIT_PARAMETER
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_assistant.services.bedrock_client import (
    REASON_BUSY,
    STOP_CALLS,
    UNREADABLE_ARGUMENTS,
    AssistantUnavailable,
    BedrockClient,
)

SCHEMA = {"type": "object", "properties": {"rows": {"type": "array"}}, "required": ["rows"]}
USAGE = {"input": 10, "cache_read": 0, "cache_write": 0, "output": 5}


class StubClient:
    """Bedrock as a script: the one call answers the events, or raises the error, and is kept."""

    def __init__(self, events=(), error=None):
        self.events, self.error, self.requests = events, error, []

    def converse_stream(self, system, messages, operations, timeout, must_call=False, max_tokens=None):
        self.requests.append(
            {
                "system": system,
                "messages": messages,
                "operations": operations,
                "timeout": timeout,
                "must_call": must_call,
                "max_tokens": max_tokens,
            }
        )
        if self.error:
            raise self.error
        yield from self.events


def calling(arguments):
    return [
        {"call": {"id": "call-0", "operation": "answer.give", "arguments": arguments}},
        {"stop": STOP_CALLS},
        {"usage": USAGE},
    ]


@tagged("post_install", "-at_install")
class AssistantAnswerTest(TransactionCase):
    def ask(self, client):
        model = type(self.env[MODEL_ASSISTANT_ANSWER])
        with patch.object(model, "_client", lambda _answer: client):
            return self.env[MODEL_ASSISTANT_ANSWER]._structured("Name the rows.", "The rows", SCHEMA, 60, 100)

    def used(self):
        return self.env[MODEL_ASSISTANT_USAGE]._used(limits.company_day(self.env), self.env.uid)[1]

    def test_the_answer_is_what_the_model_called_with_and_its_tokens_count(self):
        client, before = StubClient(calling({"rows": ["a"]})), self.used()

        self.assertEqual(self.ask(client), ({"rows": ["a"]}, ""))

        [request] = client.requests
        self.assertEqual(
            (request["system"], request["timeout"], request["must_call"], request["max_tokens"]),
            ("Name the rows.", 60, True, 100),
        )
        self.assertEqual(request["messages"], [{"role": "person", "content": [{"text": "The rows"}]}])
        [operation] = request["operations"]
        self.assertEqual(operation.input_schema, SCHEMA)
        self.assertEqual(self.used() - before, 15)

    def test_the_laboratory_limit_refuses_before_anything_is_sent(self):
        self.env["ir.config_parameter"].set_int(LABORATORY_LIMIT_PARAMETER, 100)
        self.env[MODEL_ASSISTANT_USAGE]._add(self.env.uid, limits.company_day(self.env), 100)
        client = StubClient(calling({"rows": []}))

        self.assertEqual(self.ask(client), (None, "daily limit reached"))
        self.assertFalse(client.requests)

    def test_an_answer_that_is_no_readable_call_is_no_answer(self):
        answers = {
            "text instead of a call": [{"text": "I cannot say."}, {"stop": "end_turn"}, {"usage": USAGE}],
            "arguments that are not JSON": calling({UNREADABLE_ARGUMENTS: '{"rows": ['}),
        }
        for label, events in answers.items():
            with self.subTest(label):
                self.assertEqual(self.ask(StubClient(events)), (None, "unreadable answer"))

    def test_bedrock_not_answering_gives_its_reason(self):
        client = StubClient(error=AssistantUnavailable(REASON_BUSY, "ThrottlingException"))

        self.assertEqual(self.ask(client), (None, "busy (ThrottlingException)"))

    def test_a_request_that_must_call_tells_bedrock_so(self):
        sent = []
        operation = SimpleNamespace(name="answer.give", description="Give the answer.", input_schema=SCHEMA)

        def send(_client, request, _timeout):
            sent.append(request)
            return {"stream": []}

        with patch.object(BedrockClient, "_send", send):
            list(
                BedrockClient("a-model").converse_stream("System", [], [operation], 60, must_call=True, max_tokens=100)
            )

        [request] = sent
        self.assertEqual(request["toolConfig"]["toolChoice"], {"any": {}})
        self.assertEqual(request["inferenceConfig"], {"maxTokens": 100})
