from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.notifications import EVENT_COLLECTION_FAILED


@tagged("post_install", "-at_install")
class TestCollectionFailure(OrderCase):
    """A collection trip on which the customer hands nothing over: the order shows the failed collection with its
    reason, its salesperson is told, and Sales starts another collection."""

    def failed_order(self):
        staff = self.route_collection_to_delivery_staff()
        order = self.make_confirmed_order()
        order.with_user(self.sales).action_start_sample_collection()
        task = self.collection_tasks(order)
        task.write({"assignee_id": staff.id, "status": "assigned"})
        task.with_user(staff.user_id).action_start()
        task.with_user(staff.user_id).action_collection_failed("Nobody was at the site")
        return order, task

    def test_the_order_shows_the_failed_collection_with_its_reason(self):
        order, task = self.failed_order()

        self.assertEqual(task.status, "cancelled")
        as_sales = order.with_user(self.sales)
        self.assertEqual(
            (as_sales.collection_stage, as_sales.collection_failure_reason), ("failed", "Nobody was at the site")
        )
        self.assertEqual(set(order.test_request_id.sample_ids.mapped("status")), {"expected"})

    def test_the_salesperson_is_told_once_to_arrange_another_collection(self):
        order, task = self.failed_order()

        notices = self.env["mail.message"].search(
            [("model", "=", order._name), ("res_id", "=", order.id), ("subtype_id.code", "=", EVENT_COLLECTION_FAILED)]
        )
        self.assertEqual(len(notices), 1)
        self.assertIn(self.sales.partner_id, notices.notification_ids.res_partner_id)
        task._notify_collection_failed()
        self.assertEqual(
            self.env["mail.message"].search_count(
                [
                    ("model", "=", order._name),
                    ("res_id", "=", order.id),
                    ("subtype_id.code", "=", EVENT_COLLECTION_FAILED),
                ]
            ),
            1,
        )

    def test_sales_starts_another_collection_after_a_failed_one(self):
        order, _task = self.failed_order()

        order.with_user(self.sales).action_start_sample_collection()

        self.assertEqual(sorted(self.collection_tasks(order).mapped("status")), ["cancelled", "open"])
        order.invalidate_recordset()
        self.assertEqual((order.collection_stage, order.collection_failure_reason), ("waiting", False))
