from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

FOLLOW_UP_TYPE = "sol_commerce.task_type_quotation_follow_up"
REVISION_TYPE = "sol_commerce.task_type_quotation_revision"
CONFIRMATION_TYPE = "sol_commerce.task_type_order_confirmation"
COLLECTION_START_TYPE = "sol_commerce.task_type_collection_start"


@tagged("post_install", "-at_install")
class TestOrderLifecycleTasks(OrderCase):
    def order_task(self, order, task_type):
        return self.env[MODEL_TASK].search(
            [
                ("document_model", "=", order._name),
                ("document_id", "=", order.id),
                ("type_id", "=", self.env.ref(task_type).id),
            ]
        )

    def open_tasks_of(self, user):
        return (
            self.env[MODEL_TASK]
            .with_user(user)
            .search([("is_mine", "=", True), ("status", "in", ("assigned", "in_progress"))])
        )

    def test_a_paid_quotation_leaves_the_order_to_confirm_on_the_salespersons_list(self):
        order = self.sent_order()

        self.pay_advance(order)

        self.assertEqual(self.order_task(order, FOLLOW_UP_TYPE).status, "done")
        task = self.order_task(order, CONFIRMATION_TYPE)
        self.assertEqual((task.status, task.assignee_id), ("assigned", self.sales_person))
        self.assertIn(task, self.open_tasks_of(self.sales))

        order.with_user(self.sales).action_confirm_order()

        self.assertEqual(task.status, "done")

    def test_a_declined_quotation_leaves_its_revision_on_the_salespersons_list(self):
        order = self.sent_order()

        order._latest_quotation().action_decline("Too expensive")

        task = self.order_task(order, REVISION_TYPE)
        self.assertEqual((task.status, task.assignee_id), ("assigned", self.sales_person))
        self.assertIn(task, self.open_tasks_of(self.sales))

        order.with_user(self.sales).action_revise_quotation()
        self.assertEqual(task.status, "assigned", "The revision is done once it is sent.")
        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(task.status, "done")

    def test_a_declined_quotation_is_revised_before_it_is_sent_again(self):
        order = self.sent_order()
        order._latest_quotation().action_decline("Too expensive")

        with self.assertRaisesRegex(UserError, "Revise it to send a new revision"):
            order.with_user(self.sales).action_send_quotation()

    def test_a_confirmed_order_leaves_its_sample_collection_to_start(self):
        self.route_collection_to_delivery_staff()
        order = self.make_confirmed_order()

        task = self.order_task(order, COLLECTION_START_TYPE)
        self.assertEqual((task.status, task.assignee_id), ("assigned", self.sales_person))
        self.assertIn(task, self.open_tasks_of(self.sales))

        order.with_user(self.sales).action_start_sample_collection(
            appointment=fields.Datetime.now() + timedelta(hours=2)
        )

        self.assertEqual(task.status, "done")

    def test_confirming_an_order_sent_without_an_advance_leaves_nothing_to_confirm(self):
        self.allow_credit()
        order = self.make_quotable_order()
        order.write({"source": "sales", "advance_method": "none", "user_id": self.head.id})
        order.with_user(self.head).action_send_quotation()

        order.with_user(self.head).action_confirm_order()

        self.assertEqual(order.order_status, "confirmed")
        self.assertFalse(self.order_task(order, CONFIRMATION_TYPE))

    def test_cancelling_the_order_cancels_its_open_revision(self):
        order = self.sent_order()
        order._latest_quotation().action_decline("Not needed")

        order.with_user(self.sales).action_sales_cancel()

        self.assertEqual(self.order_task(order, REVISION_TYPE).status, "cancelled")

    def test_a_revision_shows_as_being_revised_until_it_is_sent(self):
        order = self.sent_order()
        order._latest_quotation().action_decline("Too expensive")

        order.with_user(self.sales).action_revise_quotation()

        self.assertEqual(order.quotation_follow_up, "revising")
        order.with_user(self.sales).action_send_quotation()
        self.assertEqual(order.quotation_follow_up, "unpaid")
