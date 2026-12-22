from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .support_case import SupportCase
from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_TASK

WAITING_TYPE = "sol_commerce.task_type_support_request_waiting"
DUPLICATE_TYPE = "sol_commerce.task_type_duplicate_customer_review"
FOLLOW_UP_TYPE = "sol_commerce.task_type_quotation_follow_up"
REVISION_TYPE = "sol_commerce.task_type_quotation_revision"
CONFIRMATION_TYPE = "sol_commerce.task_type_order_confirmation"
CANCELLATION_TYPE = "sol_commerce.task_type_order_cancellation"


@tagged("post_install", "-at_install")
class TestWaitingSalesTasks(SupportCase):
    """The steps that wait on Sales, from a support request nobody took to a cancellation request the order outran,
    are tasks."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        sales_role = cls.sales_person.role_ids
        cls.env.ref(WAITING_TYPE).role_id = sales_role
        cls.env.ref(DUPLICATE_TYPE).role_id = sales_role

    def typed_tasks(self, record, task_type):
        return self.env[MODEL_TASK].search(
            [
                ("document_model", "=", record._name),
                ("document_id", "=", record.id),
                ("type_id", "=", self.env.ref(task_type).id),
            ]
        )

    def queue(self, user):
        return self.env[MODEL_TASK].with_user(user).search([("in_my_queue", "=", True)])

    def test_claiming_an_untaken_request_from_the_sales_queue_takes_it(self):
        request = self.open_request(subject="Export certificate")
        waiting = self.typed_tasks(request, WAITING_TYPE)
        self.assertEqual(waiting.status, "open")
        self.assertTrue(waiting.deadline)
        self.assertIn(waiting, self.queue(self.sales))
        self.assertIn(waiting, self.queue(self.other_sales))

        waiting.with_user(self.other_sales).action_claim()

        self.assertEqual(request.handled_by_id, self.other_sales)
        self.assertEqual((waiting.status, waiting.assignee_id), ("done", self.other_person))
        answer = self.tasks_of(request) - waiting
        self.assertEqual((answer.assignee_id, answer.status), (self.other_person, "assigned"))

    def test_answering_or_closing_an_untaken_request_finishes_its_waiting_task(self):
        answered = self.open_request(subject="Export certificate")
        closed = self.open_request(subject="Old question")

        self.write_on(answered, self.sales, "We can issue one.")
        closed.with_user(self.head).action_close()

        self.assertEqual(self.typed_tasks(answered, WAITING_TYPE).status, "done")
        self.assertEqual(self.typed_tasks(closed, WAITING_TYPE).status, "done")

    def test_a_possible_duplicate_waits_for_sales_until_cleared_or_merged(self):
        customers = self.env[MODEL_CUSTOMER]
        cleared = customers.create(
            {
                "partner_id": self.env["res.partner"].create({"name": "Cong ty Nuoc (registered)"}).id,
                "duplicate_of_id": self.customer_record.id,
            }
        )
        merged = customers.create(
            {
                "partner_id": self.env["res.partner"].create({"name": "Cong ty Nuoc (again)"}).id,
                "duplicate_of_id": self.customer_record.id,
            }
        )
        review = self.typed_tasks(cleared, DUPLICATE_TYPE)
        merge_review = self.typed_tasks(merged, DUPLICATE_TYPE)
        self.assertEqual(review.status, "open")
        self.assertIn(review, self.queue(self.sales))

        cleared.action_clear_duplicate()
        merged.action_merge_duplicate()

        self.assertEqual(review.status, "done")
        self.assertEqual(merge_review.status, "done")

    def test_revising_a_sent_quotation_gives_the_salesperson_its_revision(self):
        order = self.sent_order()
        follow_up = self.typed_tasks(order, FOLLOW_UP_TYPE)

        order.with_user(self.sales).action_revise_quotation()

        revision = self.typed_tasks(order, REVISION_TYPE)
        self.assertEqual(follow_up.status, "done")
        self.assertEqual((revision.status, revision.assignee_id), ("assigned", self.sales_person))
        order.with_user(self.sales).action_send_quotation()
        self.assertEqual(revision.status, "done")

    def test_revising_an_accepted_quotation_replaces_its_confirmation(self):
        order = self.sent_order()
        self.pay_advance(order)
        confirmation = self.typed_tasks(order, CONFIRMATION_TYPE)

        order.with_user(self.sales).action_revise_quotation()

        self.assertEqual(confirmation.status, "cancelled")
        self.assertEqual(self.typed_tasks(order, REVISION_TYPE).status, "assigned")

    def test_an_expired_quotation_keeps_its_follow_up_until_its_deadline_is_extended(self):
        order = self.sent_order()
        follow_up = self.typed_tasks(order, FOLLOW_UP_TYPE)
        order.payment_deadline = fields.Datetime.now() - timedelta(days=1)

        self.env[MODEL_QUOTATION]._flag_expired()

        self.assertEqual(order._latest_quotation().status, "expired")
        self.assertEqual(follow_up.status, "assigned")
        order.payment_deadline = fields.Datetime.now() + timedelta(days=2)
        self.assertEqual((follow_up.status, follow_up.deadline), ("assigned", order.payment_deadline))

    def test_cancelling_the_order_accepts_its_open_cancellation_request(self):
        order = self.make_confirmed_order()
        request = order.with_user(self.portal).action_request_cancellation("Please cancel")
        task = self.typed_tasks(request, CANCELLATION_TYPE)
        self.assertTrue(task.deadline)

        order.with_user(self.head).action_sales_cancel()

        self.assertEqual((request.status, request.decided_by_id), ("accepted", self.head))
        self.assertEqual(task.status, "done")

    def test_completing_the_order_declines_its_open_cancellation_request(self):
        order = self.make_confirmed_order()
        request = order.with_user(self.portal).action_request_cancellation("Please cancel")
        task = self.typed_tasks(request, CANCELLATION_TYPE)

        order.sudo()._set_status("completed")

        self.assertEqual(request.status, "declined")
        self.assertIn("completed", request.reply or "")
        self.assertEqual(task.status, "cancelled")
        self.assertTrue(order.message_ids.filtered(lambda message: "declined" in (message.body or "")))
