from odoo.tests import tagged

from .portal_case import PortalCase


@tagged("post_install", "-at_install")
class TestPaymentRequestPortal(PortalCase):
    """The customer reads a payment request's own amounts: what it asks for, what was paid on it and what is still
    needed."""

    def test_the_balance_request_shows_no_advance_beside_its_own_amounts(self):
        order = self.make_quotable_order([(self.lead_product, 4)])
        order.write({"advance_mode": "percentage", "advance_value": 30})
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()
        balance = order.payment_request_id
        advance = order.amount_total - balance.amount

        (card,) = self.find(self.tree(f"/orders/{order.id}"), "//section[@id='medilab_payment_request']")
        labels = [label.strip() for label in self.texts(card, ".//dt/text()")]

        self.assertEqual(balance.kind, "balance")
        self.assertIn("Requested amount", labels)
        self.assertIn("Still needed", labels)
        self.assertNotIn("Already applied to the order", labels)
        self.assertNotIn("Verified payments", labels)
        self.assertNotIn("Collection method", labels)
        self.assertIn(f"{int(balance.amount):,}", card.text_content())
        self.assertNotIn(f"{int(advance):,}", card.text_content())
