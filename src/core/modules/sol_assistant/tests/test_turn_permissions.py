from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_MESSAGE, MODEL_ASSISTANT_USAGE
from odoo.addons.sol_assistant.constants.operations import TIER_WRITE
from odoo.addons.sol_assistant.constants.settings import LABORATORY_LIMIT_PARAMETER
from odoo.addons.sol_assistant.services import limits, operations
from odoo.addons.sol_assistant.services.operations import assistant_operation, declared_operations
from odoo.addons.sol_assistant.tests.assistant_case import AssistantCase, StubClient, calling


@tagged("post_install", "-at_install")
class TurnPermissionsTest(AssistantCase):
    """What the model is given runs as the person, in their mode, and only within their limits."""

    def test_the_head_reads_the_booking_and_the_task_of_their_department(self):
        client = StubClient(calling(("today.read", {})), [{"text": "Done."}, {"stop": "end_turn"}])
        _events, conversation = self.run_turn(self.head, client)
        answers = self.answers(conversation)
        self.assertIn(self.booking.machine_id.name, answers)
        self.assertIn(self.tester.name, answers)

    def test_a_tester_gets_nothing_of_another_department(self):
        client = StubClient(calling(("today.read", {}), ("task.list", {"list": "open"})))
        _events, conversation = self.run_turn(self.chemist, client)
        answers = self.answers(conversation)
        self.assertNotIn('"refused"', answers)
        self.assertNotIn(self.booking.machine_id.name, answers)
        self.assertNotIn(self.tester.name, answers)
        self.assertNotIn(self.test.sample_id.code, answers)

    def test_sales_never_reads_a_machine_a_tester_or_a_time_of_day(self):
        client = StubClient(calling(("today.read", {}), ("task.list", {"list": "queue"})))
        _events, conversation = self.run_turn(self.sales, client)
        answers = self.answers(conversation)
        self.assertNotIn('"refused"', answers)
        self.assertNotIn(self.booking.machine_id.name, answers)
        self.assertNotIn(self.tester.name, answers)
        for start in (self.booking.starts_at, self.booking.ends_at):
            self.assertNotIn(start.strftime("%Y-%m-%dT%H:%M"), answers)

    def test_read_only_refuses_every_call_that_is_not_a_read(self):
        ran = []

        def assign(env, arguments):
            ran.append(arguments)
            return {}

        with patch.dict(operations._OPERATIONS):
            assistant_operation(
                "test.change",
                "Assign.",
                {"type": "object", "properties": {}},
                TIER_WRITE,
                category="tasks",
                summary=assign,
                confirmation=lambda *_: "Done.",
            )(assign)
            try:
                client = StubClient(calling(("test.change", {})))
                events, conversation = self.run_turn(self.tester, client)
            finally:
                declared_operations.cache_clear()
        declared_operations.cache_clear()
        self.assertFalse(ran)
        self.assertTrue(all(not operation.changes for operation in client.requests[0]["operations"]))
        steps = [event for event in events if event["type"] == "step"]
        self.assertEqual(steps[-1]["state"], "refused")
        self.assertIn('"refused"', self.answers(conversation))

    def test_the_limits_refuse_before_anything_is_sent(self):
        self.env["ir.config_parameter"].set_int(LABORATORY_LIMIT_PARAMETER, 100)
        self.env[MODEL_ASSISTANT_USAGE]._add(self.head.user_id.id, limits.company_day(self.env), 100)
        client = StubClient()
        events, conversation = self.run_turn(self.tester, client)
        self.assertEqual([event["type"] for event in events], ["limit", "done"])
        self.assertFalse(client.requests)
        self.assertFalse(self.env[MODEL_ASSISTANT_MESSAGE].search([("conversation_id", "=", conversation.id)]))
