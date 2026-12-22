from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import (
    MODEL_QUOTATION_APPROVAL_THRESHOLDS,
    MODEL_QUOTATION_DECLINE,
    MODEL_SALE_ORDER,
    MODEL_SALE_ORDER_DISCOUNT,
)
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER, APPROVAL_TOTAL_PARAMETER
from odoo.addons.sol_commerce.constants.tasks import QUOTATION_APPROVAL_ACTION
from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_SIGNING
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_CHAIN,
    MODEL_APPROVAL_LEVEL,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_ROLE,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id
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
        cls.chain = chain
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

    def approval_tasks(self, order):
        return (
            self.env[MODEL_TASK]
            .sudo()
            .search([("document_model", "=", MODEL_SALE_ORDER), ("document_id", "=", order.id)])
            .filtered(lambda task: task.type_id.action == QUOTATION_APPROVAL_ACTION)
        )

    def test_each_level_gets_its_own_task_and_notice_and_a_withdrawal_cancels_it(self):
        directors = self.env[MODEL_ROLE].create({"code": "sales_director", "name": "Sales director"})
        director = self.env[MODEL_PERSON].create(
            {"name": "Pham Van Duc", "login": "sales.director", "role_ids": [Command.link(persisted_id(directors))]}
        )
        self.env[MODEL_APPROVAL_LEVEL].create(
            {"chain_id": self.chain.id, "sequence": 20, "name": "Sales director", "role_id": directors.id}
        )
        order = self.discounted_order()

        order.with_user(self.sales).action_request_approval()
        first = self.approval_tasks(order)
        self.assertEqual(first.role_id, self.head_person.role_ids)
        self.assertFalse(first.with_user(director.user_id).in_my_queue)

        order.with_user(self.head).action_request_sign()
        second = self.approval_tasks(order) - first
        self.assertEqual((first.status, first.assignee_id), ("done", self.head_person))
        self.assertEqual(second.role_id, directors)
        self.assertEqual(second.status, "open")
        self.assertTrue(second.with_user(director.user_id).in_my_queue)
        requested = self.env.ref("sol_commerce.event_quotation_approval_requested")
        self.assertEqual(len(order.message_ids.filtered(lambda message: message.subtype_id == requested)), 2)

        order.with_user(self.head).action_withdraw()
        self.assertEqual(order.quotation_approval, "needed")
        self.assertEqual(second.status, "cancelled")

    def test_a_quotation_sent_without_the_approval_it_asked_for_cancels_the_approval_task(self):
        order = self.discounted_order()
        order.with_user(self.sales).action_request_approval()
        task = self.approval_tasks(order)
        order._catalog_lines().discount = 0

        self.send(order)

        self.assertEqual(task.status, "cancelled")

    def test_cancelling_the_order_cancels_its_approval_task(self):
        order = self.discounted_order()
        order.with_user(self.sales).action_request_approval()

        order.with_user(self.sales).action_sales_cancel()

        self.assertEqual(self.approval_tasks(order).status, "cancelled")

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
