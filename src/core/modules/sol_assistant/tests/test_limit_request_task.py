from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.limits import REQUEST_REQUESTED
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_LIMIT_REQUEST
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

LIMIT_TASK_TYPE = "sol_assistant.task_type_assistant_limit_request"


@tagged("post_install", "-at_install")
class TestLimitRequestTask(TransactionCase):
    """Le Thi Hoa reached the daily limit of the assistant and asks the administrators for more."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person = cls.env[MODEL_PERSON].create({"name": "Le Thi Hoa", "login": "assistant.limit"})
        cls.administrator = cls.env.ref("base.user_admin")

    def ask(self, reason="A report is due today."):
        return self.env[MODEL_ASSISTANT_LIMIT_REQUEST].with_user(self.person.user_id)._request(reason)

    def task_of(self, request):
        return self.env[MODEL_TASK].search([("document_model", "=", request._name), ("document_id", "=", request.id)])

    def test_a_request_for_more_waits_for_the_administrators_until_one_grants_it(self):
        request = self.ask()

        task = self.task_of(request)
        self.assertEqual((task.type_id, task.status), (self.env.ref(LIMIT_TASK_TYPE), "open"))
        self.assertIn("report is due", str(task.note))
        self.assertTrue(task.deadline)
        queue = self.env[MODEL_TASK].with_user(self.administrator).search([("in_my_queue", "=", True)])
        self.assertIn(task, queue)
        self.assertEqual(self.ask(), request)
        self.assertEqual(len(self.task_of(request)), 1)

        request.with_env(self.env).action_grant_reset()

        self.assertEqual(task.status, "done")

    def test_declining_the_request_finishes_its_task(self):
        request = self.ask().with_env(self.env)
        request.decline_reason = "The laboratory used its share of today."

        request.action_decline()

        self.assertEqual(self.task_of(request).status, "done")

    def test_a_request_left_waiting_gets_its_task_once(self):
        request = self.ask()
        self.task_of(request).status = "cancelled"
        waiting = self.env[MODEL_ASSISTANT_LIMIT_REQUEST].search([("state", "=", REQUEST_REQUESTED)])

        waiting._create_task()
        waiting._create_task()

        self.assertEqual(sorted(self.task_of(request).mapped("status")), ["cancelled", "open"])
