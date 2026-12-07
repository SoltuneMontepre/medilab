from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestQuotationExpiry(OrderCase):
    def test_expired_quotation_does_not_cancel_the_order(self):
        order = self.sent_order()
        order.payment_deadline = fields.Datetime.now() - timedelta(days=1)

        self.env[MODEL_QUOTATION]._flag_expired()

        self.assertEqual(order._latest_quotation().status, "expired")
        self.assertEqual(order.quotation_follow_up, "expired")
        self.assertEqual(order.order_status, "claimed")
        self.assertNotEqual(order.state, "cancel")

    def test_quotation_before_its_deadline_stays_sent(self):
        order = self.sent_order()

        self.env[MODEL_QUOTATION]._flag_expired()

        self.assertEqual(order._latest_quotation().status, "sent")

    def test_extending_the_deadline_clears_expired(self):
        order = self.sent_order()
        order.payment_deadline = fields.Datetime.now() - timedelta(days=1)
        self.env[MODEL_QUOTATION]._flag_expired()

        order.payment_deadline = fields.Datetime.now() + timedelta(days=2)

        self.assertEqual(order._latest_quotation().status, "sent")
        self.assertEqual(order.quotation_follow_up, "unpaid")
        self.assertEqual(order.order_status, "claimed")
        self.assertTrue(
            any("is available again" in (message.body or "") for message in order.message_ids),
            "The order chatter should tell Sales that the extended quotation is available again.",
        )

    def test_a_deadline_extended_before_the_expiry_lock_keeps_the_quotation_sent(self):
        order = self.sent_order()
        order.payment_deadline = fields.Datetime.now() - timedelta(days=1)
        extended_deadline = fields.Datetime.now() + timedelta(days=1)
        lock_orders = type(order)._lock_payment_orders
        extended = False

        def extend_before_lock(orders):
            nonlocal extended
            if not extended:
                extended = True
                order.payment_deadline = extended_deadline
            return lock_orders(orders)

        with patch.object(type(order), "_lock_payment_orders", extend_before_lock):
            self.env[MODEL_QUOTATION]._flag_expired()

        self.assertEqual(order.payment_deadline, extended_deadline)
        self.assertEqual(order._latest_quotation().status, "sent")
        self.assertEqual(order.payment_request_id.state, "open")

    def test_moving_the_deadline_back_does_not_expire_by_itself(self):
        order = self.sent_order()

        order.payment_deadline = fields.Datetime.now() - timedelta(days=1)

        self.assertEqual(order._latest_quotation().status, "sent")

    def test_an_expired_quotation_is_revised_and_sent_as_a_new_revision(self):
        order = self.sent_order()
        first = order._latest_quotation()
        order.payment_deadline = fields.Datetime.now() - timedelta(days=1)
        self.env[MODEL_QUOTATION]._flag_expired()

        order.with_user(self.sales).action_revise_quotation()
        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(first.status, "replaced")
        self.assertEqual(order._latest_quotation().status, "sent")
        self.assertGreater(assert_instance(order.payment_deadline, datetime), fields.Datetime.now())
