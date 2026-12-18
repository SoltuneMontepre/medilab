from contextlib import contextmanager
from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.sol_assistant.constants.assistant import ACTION_SIGNING, ORIGIN_PHONE, SUMMARY_SIGN
from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_assistant.constants.operations import TIER_WRITE
from odoo.addons.sol_assistant.controllers import laboratory_api_assistant
from odoo.addons.sol_assistant.services import operations
from odoo.addons.sol_assistant.services.document_reads import searchable_name
from odoo.addons.sol_assistant.services.operations import assistant_operation, declared_operations
from odoo.addons.sol_assistant.services.parts import tagging
from odoo.addons.sol_assistant.services.turn import Turn
from odoo.addons.sol_assistant.tests.assistant_case import StubClient, calling
from odoo.addons.sol_laboratory.constants.laboratory_files import IDEMPOTENCY_CONFLICT, NOT_FOUND
from odoo.addons.sol_laboratory.tests.mobile_phones import PhoneCalls, phone_person

# The warning a change shows, which the person ticks before Do it.
WARNING = "The deadline is past the request's report date."


@tagged("post_install", "-at_install")
class TestAssistantPhone(PhoneCalls):
    """The assistant on Medilab Mobile: a message the phone sends again runs one turn, the changes it proposes have
    the phone as their origin and are made with the warnings ticked or cancelled, a record is tagged with @, and a
    document to sign is reported once its signing screen is left."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person = phone_person(cls.env, "Đặng Thị Lan", "lan.assistant", None, ("person_read_all",))

    def setUp(self):
        super().setUp()
        self.made = []

        def make(env, arguments):
            self.made.append(arguments)
            return {"done": True}

        self.enterContext(patch.dict(operations._OPERATIONS))
        assistant_operation(
            "test.deadline",
            "Change the deadline.",
            {"type": "object", "properties": {"days": {"type": "integer"}}},
            TIER_WRITE,
            category=CATEGORY_ALWAYS,
            summary=lambda env, arguments: {
                "kind": "fields",
                "document": None,
                "changes": [{"field": "Deadline", "before": "", "after": f"{arguments['days']} days"}],
                "warnings": [{"text": WARNING, "acknowledge": True}],
            },
            confirmation=lambda *_: "The deadline was changed.",
        )(make)
        declared_operations.cache_clear()
        self.addCleanup(declared_operations.cache_clear)

    @contextmanager
    def scripted(self, *rounds):
        """The phone's turns answered by Bedrock as the script says; yields the client, which keeps every call."""
        client = StubClient(*rounds)

        def scripted_turn(*args, **kwargs):
            return Turn(*args, client=client, **kwargs)

        with patch.object(laboratory_api_assistant, "Turn", scripted_turn):
            yield client

    def conversation(self, mode="ask_first"):
        started = self.answered(self.on_phone(self.person, "POST", "/assistant/conversations", {"mode": mode}))
        return self.env[MODEL_ASSISTANT_CONVERSATION].browse(started["id"])

    def send(self, conversation, text, key):
        path = f"/assistant/conversations/{conversation.id}/messages"
        return self.on_phone(self.person, "POST", path, {"text": text}, headers={"Idempotency-Key": key})

    def messages(self, conversation):
        return self.env[MODEL_ASSISTANT_MESSAGE].search([("conversation_id", "=", conversation.id)])

    def test_a_message_sent_again_runs_its_turn_once(self):
        conversation = self.conversation()
        with self.scripted() as client:
            first = self.answered(self.send(conversation, "Are my tasks done?", "message-1"))["events"]
            called = len(client.requests)
            again = self.answered(self.send(conversation, "Are my tasks done?", "message-1"))["events"]

        self.assertTrue(called)
        self.assertEqual(len(client.requests), called)
        self.env.invalidate_all()
        sent = self.messages(conversation).filtered(lambda message: message.role == "person")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent.idempotency_key, "message-1")
        self.assertEqual(sent.sent_by_device_id.user_id, self.person.user_id)
        texts = [event["text"] for event in again if event["type"] == "text"]
        self.assertTrue(texts)
        self.assertEqual(texts, [event["text"] for event in first if event["type"] == "text"])
        self.assertEqual([again[0]["type"], again[-1]["type"]], ["title", "done"])
        self.assertNotIn("person", [event["type"] for event in again])

    def test_a_key_sent_with_another_conversation_is_refused(self):
        first, other = self.conversation(), self.conversation()
        with self.scripted():
            self.answered(self.send(first, "What waits for me?", "message-2"))
            refused = self.send(other, "What waits for me?", "message-2")

        self.assertApiRefused(IDEMPOTENCY_CONFLICT, refused)
        self.env.invalidate_all()
        self.assertFalse(self.messages(other))

    def test_a_change_from_the_phone_is_made_with_its_warning_ticked(self):
        conversation = self.conversation()
        with self.scripted(calling(("test.deadline", {"days": 3}))):
            events = self.answered(self.send(conversation, "Give me three more days", "message-3"))["events"]
        card = next(event["action"] for event in events if event["type"] == "action")
        action = self.env[MODEL_ASSISTANT_ACTION].browse(card["id"])
        self.assertEqual(action.origin, ORIGIN_PHONE)
        self.assertEqual(card["summary"]["warnings"], [{"text": WARNING, "acknowledge": True}])

        with self.scripted():
            unticked = self.answered(self.on_phone(self.person, "POST", f"/assistant/actions/{action.id}/do"))
        self.assertEqual([event["type"] for event in unticked["events"]], ["error"])
        self.env.invalidate_all()
        self.assertEqual(action.state, "proposed")
        self.assertFalse(self.made)

        with self.scripted():
            body = {"acknowledged": [0]}
            self.answered(self.on_phone(self.person, "POST", f"/assistant/actions/{action.id}/do", body))
        self.env.invalidate_all()
        self.assertEqual(action.state, "done")
        self.assertEqual(action.acknowledged, [0])
        self.assertEqual(self.made, [{"days": 3}])

    def test_typing_at_finds_the_records_the_person_may_tag(self):
        found = self.answered(self.on_phone(self.person, "GET", "/assistant/records?q=Đặng Thị Lan"))["records"]

        self.assertIn(("medilab.person", self.person.id), [(chip["model"], chip["id"]) for chip in found])
        self.assertEqual(self.answered(self.on_phone(self.person, "GET", "/assistant/records?q="))["records"], [])

    def test_typing_a_code_no_record_has_finds_nothing(self):
        self.assertEqual(tagging.search(self.env, "ZZ.99.0042 nothing"), [])
        self.assertFalse(searchable_name(self.env["medilab.plan.revision.move"]))
        self.assertTrue(searchable_name(self.env["medilab.person"]))

    def test_a_change_kept_for_later_is_cancelled_from_the_phone(self):
        conversation = self.conversation()
        with self.scripted(calling(("test.deadline", {"days": 3}))):
            events = self.answered(self.send(conversation, "Give me three more days", "message-4"))["events"]
        action = self.env[MODEL_ASSISTANT_ACTION].browse(
            next(e["action"]["id"] for e in events if e["type"] == "action")
        )
        self.answered(self.on_phone(self.person, "POST", f"/assistant/actions/{action.id}/wait"))

        cancelled = self.answered(self.on_phone(self.person, "POST", f"/assistant/actions/{action.id}/cancel"))

        self.assertEqual(cancelled["state"], "cancelled")
        self.env.invalidate_all()
        self.assertEqual(action.state, "cancelled")
        self.assertFalse(self.made)
        other = phone_person(self.env, "Võ Văn Minh", "minh.assistant", None, ("person_read_all",))
        self.assertApiRefused(NOT_FOUND, self.on_phone(other, "POST", f"/assistant/actions/{action.id}/cancel"))

    def test_leaving_the_signing_screen_unsigned_cancels_the_signing(self):
        conversation = self.conversation()
        step = {"model": self.person._name, "id": self.person.id, "title": "Lan", "blocked": None, "needs": []}
        action = (
            self.env[MODEL_ASSISTANT_ACTION]
            .sudo()
            .create(
                {
                    "conversation_id": conversation.id,
                    "user_id": self.person.user_id.id,
                    "operation": "test.deadline",
                    "arguments": {},
                    "arguments_hash": "sign",
                    "summary": {"kind": SUMMARY_SIGN, **step},
                    "mode": "ask_first",
                    "state": ACTION_SIGNING,
                    "key": "call-sign",
                }
            )
        )
        call = {"id": "call-sign", "operation": "test.deadline", "arguments": {}}
        messages = self.env[MODEL_ASSISTANT_MESSAGE].sudo()
        messages.create({"conversation_id": conversation.id, "role": "person", "text": "Sign it"})
        messages.create({"conversation_id": conversation.id, "role": "assistant", "text": "", "calls": [call]})
        answer = {"id": "call-sign", "operation": "test.deadline", "action": {"id": action.id}}
        messages.create({"conversation_id": conversation.id, "role": "operation", "answers": [answer]})

        def sign_event():
            read = self.answered(self.on_phone(self.person, "GET", f"/assistant/conversations/{conversation.id}"))
            return next(event for event in read["events"] if event["type"] == "sign")

        self.assertEqual((sign_event()["action_id"], sign_event()["state"]), (action.id, ACTION_SIGNING))
        ended = self.answered(self.on_phone(self.person, "POST", f"/assistant/actions/{action.id}/signed"))

        self.assertEqual(ended["state"], "cancelled")
        self.assertEqual(sign_event()["state"], "cancelled")
