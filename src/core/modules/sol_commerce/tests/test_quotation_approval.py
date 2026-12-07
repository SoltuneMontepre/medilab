from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import (
    MODEL_QUOTATION_APPROVAL_THRESHOLDS,
    MODEL_QUOTATION_DECLINE,
    MODEL_SALE_ORDER,
    MODEL_SALE_ORDER_DISCOUNT,
)
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER, APPROVAL_TOTAL_PARAMETER
from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_SIGNING
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_CHAIN,
    MODEL_APPROVAL_LEVEL,
    MODEL_PERMISSION,
    MODEL_SIGNING_CONFIRMATION,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.signing_ready import make_ready


@tagged("post_install", "-at_install")
class TestQuotationApproval(OrderCase):
    """Above a discount of 20%, Sales sends a quotation once the Head of Sales, the only level of its chain, signs it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chains = cls.env[MODEL_APPROVAL_CHAIN].with_context(active_test=False)
        chain = chains.search([("document_model", "=", MODEL_SALE_ORDER), ("purpose", "=", PURPOSE_SIGNING)])
        chain = chain or chains.create(
            {"document_model": MODEL_SALE_ORDER, "purpose": PURPOSE_SIGNING, "name": "Quotation approval"}
        )
        chain.active = True
        chain.level_ids.unlink()
        cls.env[MODEL_APPROVAL_LEVEL].create(
            {
                "chain_id": chain.id,
                "sequence": 10,
                "name": "Head of Sales",
                "role_id": cls.head_person.role_ids.id,
                "can_reject": True,
            }
        )
        cls.head_person.permission_ids |= cls.env[MODEL_PERMISSION].search([("code", "=", "order.sign.all")])
        make_ready(cls.head_person)
        cls.env["ir.config_parameter"].set_float(APPROVAL_DISCOUNT_PARAMETER, 20)

    def discounted_order(self, discount=50):
        order = self.make_quotable_order()
        order._catalog_lines().discount = discount
        return order

    def send(self, order, user=None):
        order.with_user(user or self.sales).action_send_quotation()

    def test_above_the_discount_threshold_sending_waits_for_the_head_of_sales(self):
        order = self.discounted_order()

        self.assertEqual(order.quotation_approval, "needed")
        self.assertEqual(order.approval_waiting_for, "Head of Sales")
        with self.assertRaises(UserError):
            self.send(order)
        with self.assertRaises(AccessError):
            order.with_user(self.sales).write({"approval_status": "approved", "approved_discount": 100})

        order.with_user(self.sales).action_request_approval()

        self.assertEqual(order.quotation_approval, "requested")
        with self.assertRaises(UserError):
            self.send(order)
        with self.assertRaises(UserError):
            order.with_user(self.sales).action_sign()

        order.with_user(self.head).action_request_sign()

        self.assertEqual(order.quotation_approval, "approved")
        self.assertFalse(order.approval_waiting_for)
        notices = order.message_ids.filtered(lambda message: "approved" in (message.body or ""))
        self.assertEqual(notices.partner_ids, self.sales.partner_id)
        self.send(order)
        self.assertEqual(order.state, "sent")

    def test_the_signature_and_decline_explain_the_approval_request(self):
        order = self.discounted_order()
        order.with_user(self.sales).action_request_approval()
        self.head_person.sudo().signing_confirmed_until = False
        steps = self.env[MODEL_SIGNING_CONFIRMATION].with_user(self.head)

        action = assert_instance(order.with_user(self.head).action_request_sign(), dict)
        signing_step = steps.browse(action["res_id"])
        decline_step = self.env[MODEL_QUOTATION_DECLINE].with_user(self.head).new({"order_id": order.id})
        summary = assert_instance(signing_step.quotation_summary, str)
        self.assertEqual(summary, decline_step.quotation_summary)
        self.assertIn(order.name, summary)
        self.assertIn("50.00%", summary)
        self.assertIn("discount exceeds its approval threshold", summary)
        self.assertEqual(order.quotation_approval, "requested")

        unrelated = steps.new({"document_model": MODEL_APPROVAL_CHAIN, "document_id": order.id})
        self.assertFalse(unrelated.quotation_summary)

    def test_within_the_thresholds_sales_sends_alone(self):
        order = self.discounted_order(20)

        self.assertFalse(order.quotation_approval)
        self.send(order)

        self.assertEqual(order.state, "sent")

    def test_a_total_above_its_threshold_needs_approval(self):
        order = self.make_quotable_order()
        self.env["ir.config_parameter"].set_float(APPROVAL_TOTAL_PARAMETER, order.amount_total - 1)

        self.assertEqual(order.quotation_approval, "needed")
        with self.assertRaises(UserError):
            self.send(order)

    def test_a_discount_on_the_whole_quotation_counts(self):
        order = self.make_quotable_order()
        self.env[MODEL_SALE_ORDER_DISCOUNT].create(
            {"sale_order_id": order.id, "discount_type": "so_discount", "discount_percentage": 0.3}
        ).action_apply_discount()

        self.assertEqual(order.quotation_approval, "needed")

    def test_the_head_of_sales_sends_a_quotation_they_prepared_alone(self):
        order = self.discounted_order()
        order.user_id = self.head

        self.assertFalse(order.quotation_approval)
        self.send(order, self.head)

        self.assertEqual(order.state, "sent")

    def test_a_declined_quotation_is_adjusted_and_requested_again(self):
        order = self.discounted_order()
        order.with_user(self.sales).action_request_approval()

        self.env[MODEL_QUOTATION_DECLINE].with_user(self.head).create(
            {"order_id": order.id, "reason": "Half price is below the cost of the tests"}
        ).action_decline()

        self.assertEqual(order.quotation_approval, "rejected")
        self.assertFalse(order.approval_waiting_for)
        notices = order.message_ids.filtered(lambda message: "below the cost" in (message.body or ""))
        self.assertEqual(notices.partner_ids, self.sales.partner_id)
        with self.assertRaises(UserError):
            self.send(order)

        order._catalog_lines().discount = 30
        order.with_user(self.sales).action_request_approval()
        order.with_user(self.head).action_request_sign()

        self.assertEqual(order.quotation_approval, "approved")
        self.send(order)

    def test_more_than_the_approved_discount_needs_approval_again(self):
        order = self.discounted_order(30)
        order.with_user(self.sales).action_request_approval()
        order.with_user(self.head).action_request_sign()
        order._catalog_lines().discount = 25

        self.assertEqual(order.quotation_approval, "approved")

        order._catalog_lines().discount = 40

        self.assertEqual(order.quotation_approval, "needed")
        with self.assertRaises(UserError):
            self.send(order)
        order.with_user(self.sales).action_request_approval()
        self.assertEqual(order.quotation_approval, "requested")

    def test_only_the_head_of_sales_sets_the_thresholds(self):
        thresholds = self.env[MODEL_QUOTATION_APPROVAL_THRESHOLDS].with_user(self.head).create({})
        self.assertEqual(thresholds.discount, 20)

        thresholds.write({"discount": 15, "total": 5000000})
        thresholds.action_save()

        params = self.env["ir.config_parameter"]
        self.assertEqual(params.get_float(APPROVAL_DISCOUNT_PARAMETER), 15)
        self.assertEqual(params.get_float(APPROVAL_TOTAL_PARAMETER), 5000000)
        with self.assertRaises(AccessError):
            self.env[MODEL_QUOTATION_APPROVAL_THRESHOLDS].with_user(self.sales).create({"discount": 90}).action_save()
        self.assertEqual(params.get_float(APPROVAL_DISCOUNT_PARAMETER), 15)

    def test_an_order_without_a_salesperson_can_be_opened_and_still_needs_the_approval(self):
        order = self.make_order([(self.lead_product, 1)])
        order._catalog_lines().discount = 50

        self.assertFalse(order.user_id)
        self.assertTrue(order._approval_needed())
