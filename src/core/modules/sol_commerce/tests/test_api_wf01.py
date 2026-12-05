import re

from odoo.tests import new_test_user, tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER
from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_SIGNING
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_CHAIN,
    MODEL_APPROVAL_LEVEL,
    MODEL_PERMISSION,
    MODEL_SIGNING_CONFIRMATION,
)
from odoo.addons.sol_laboratory.tests.json_rpc_case import JsonRpcCase
from odoo.addons.sol_laboratory.tests.signing_ready import make_ready, signing_code

ACCESS_ERROR = "odoo.exceptions.AccessError"
USER_ERROR = "odoo.exceptions.UserError"
CLAIM = "action_claim"
SEND = "action_send_quotation"
CONFIRM = "action_confirm_order"
POST = "action_post"
ALREADY_CLAIMED = "This order is already claimed."
DISCOUNT_THRESHOLD = 20


@tagged("post_install", "-at_install")
class TestApiWf01(JsonRpcCase, OrderCase):
    """WF-01 API cases: orders, quotations and payment requests called over HTTP as each role. Above a discount of
    20%, a quotation is sent once the Head of Sales, the only level of its approval chain, signs it."""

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
            {"chain_id": chain.id, "sequence": 10, "name": "Head of Sales", "role_id": cls.head_person.role_ids.id}
        )
        cls.head_person.permission_ids |= cls.env[MODEL_PERMISSION].search([("code", "=", "order.sign.all")])
        make_ready(cls.head_person)
        cls.env["ir.config_parameter"].set_float(APPROVAL_DISCOUNT_PARAMETER, DISCOUNT_THRESHOLD)
        cls.accountant = new_test_user(
            cls.env, login="api.accountant", groups="base.group_user,account.group_account_invoice"
        )

    def portal_post(self, path, page):
        """The answer to a portal form posted with the CSRF token of a page of the signed-in session."""
        match = re.search(r'name="csrf_token" value="([^"]+)"', self.url_open(page).text)
        if match is None:
            self.fail(f"{page} has no CSRF token.")
        response = self.url_open(path, data={"csrf_token": match.group(1)}, allow_redirects=False)
        self.env.invalidate_all()
        return response

    def submitted_order(self):
        return self.make_order([(self.lead_product, 1)], status="submitted")

    def claimed_order(self):
        """A submitted order the first salesperson claimed."""
        order = self.submitted_order()
        order.with_user(self.sales).action_claim()
        return order

    def discounted_order(self):
        """A quotable order whose discount of 50% is above the threshold."""
        order = self.make_quotable_order()
        order._catalog_lines().discount = 50
        return order

    def recorded_payment(self, order, method):
        """The rest of the order's advance recorded as received, which waits for the accountant."""
        request = order.sudo().payment_request_id
        return self.env[MODEL_ACCOUNT_PAYMENT]._create_request_payment(request, request.remaining_amount, method)

    def test_another_customer_cannot_reorder_the_order(self):
        order = self.submitted_order()
        self.sign_in(new_test_user(self.env, login="portal.other", groups="base.group_portal"))

        response = self.portal_post(f"/orders/{order.id}/reorder", "/catalog")

        self.assertEqual(response.status_code, 404)
        self.assertFalse(self.env[MODEL_SALE_ORDER].search([("reordered_from_id", "=", order.id)]))

    def test_a_submitted_order_becomes_the_claimed_order_of_the_salesperson_who_claims_it(self):
        order = self.submitted_order()
        self.sign_in(self.sales)

        self.call(MODEL_SALE_ORDER, CLAIM, [order.ids])

        self.assertEqual((order.order_status, order.user_id), ("claimed", self.sales))

    def test_another_salesperson_cannot_claim_an_order_already_claimed(self):
        order = self.claimed_order()
        self.other_person.permission_ids |= self.env[MODEL_PERMISSION].search([("code", "=", "order.read.all")])
        self.sign_in(self.other_sales)

        refusal = self.refusal(MODEL_SALE_ORDER, CLAIM, [order.ids])

        self.assertEqual(refusal, (USER_ERROR, ALREADY_CLAIMED))
        self.assertEqual((order.order_status, order.user_id), ("claimed", self.sales))

    def test_a_salesperson_cannot_claim_their_own_order_a_second_time(self):
        order = self.claimed_order()
        claimed_at = order.claimed_at
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, CLAIM, [order.ids])

        self.assertEqual(refusal, (USER_ERROR, ALREADY_CLAIMED))
        self.assertEqual((order.order_status, order.user_id, order.claimed_at), ("claimed", self.sales, claimed_at))

    def test_a_salesperson_without_the_permission_to_edit_orders_cannot_claim_a_submitted_order(self):
        order = self.submitted_order()
        self.other_person.permission_ids = self.other_person.permission_ids.filtered(
            lambda permission: permission.action != "edit" or permission.document_model != MODEL_SALE_ORDER
        )
        self.sign_in(self.other_sales)

        refusal = self.refusal(MODEL_SALE_ORDER, CLAIM, [order.ids])

        self.assertEqual(refusal, (ACCESS_ERROR, "You are not allowed to claim orders."))
        self.assertEqual(order.order_status, "submitted")
        self.assertFalse(order.user_id)

    def test_sales_sends_the_quotation_of_a_claimed_order_which_becomes_sent(self):
        order = self.make_quotable_order()
        self.sign_in(self.sales)

        self.call(MODEL_SALE_ORDER, SEND, [order.ids])

        quotation = order._latest_quotation()
        self.assertEqual((quotation.revision, quotation.status, order.state), (1, "sent", "sent"))

    def test_a_quotation_without_a_parameter_or_package_is_not_sent(self):
        order = self.make_order([], status="claimed", user_id=self.sales.id)
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, SEND, [order.ids])

        self.assertEqual(
            refusal, (USER_ERROR, "Add at least one parameter or service package before sending the quotation.")
        )
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.quotation_ids)

    def test_a_sent_quotation_is_not_sent_again_before_it_is_revised(self):
        order = self.sent_order()
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, SEND, [order.ids])

        self.assertEqual(refusal, (USER_ERROR, "This quotation was already sent. Revise it to send a new revision."))
        self.assertEqual(order.quotation_ids.mapped("status"), ["sent"])

    def test_a_quotation_above_the_discount_threshold_is_not_sent_before_it_is_approved(self):
        order = self.discounted_order()
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, SEND, [order.ids])

        message = (
            f"The discount or total of {order.name} is above the approval thresholds, so it is sent once Head of "
            "Sales approves it."
        )
        self.assertEqual(refusal, (USER_ERROR, message))
        self.assertEqual(order.state, "draft")
        self.assertFalse(order.quotation_ids)

    def test_sales_requests_the_approval_of_a_quotation_above_the_discount_threshold(self):
        order = self.discounted_order()
        self.assertEqual(order.approval_status, "none")
        self.sign_in(self.sales)

        self.call(MODEL_SALE_ORDER, "action_request_approval", [order.ids])

        self.assertEqual(order.approval_status, "requested")

    def test_the_head_of_sales_approves_a_requested_quotation_with_a_signing_code(self):
        order = self.discounted_order()
        order.with_user(self.sales).action_request_approval()
        self.sign_in(self.head)

        step = self.call(MODEL_SALE_ORDER, "action_request_sign", [order.ids])
        self.call(MODEL_SIGNING_CONFIRMATION, "write", [[step["res_id"]], {"code": signing_code()}])
        self.call(MODEL_SIGNING_CONFIRMATION, "action_confirm", [[step["res_id"]]])

        self.assertEqual(order.approval_status, "approved")

    def test_the_salesperson_who_requested_the_approval_cannot_approve_it(self):
        order = self.discounted_order()
        order.with_user(self.sales).action_request_approval()
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, "action_request_sign", [order.ids])

        message = "Only people with the role Head of Sales, or the role of a later level, can act at this level."
        self.assertEqual(refusal, (USER_ERROR, message))
        self.assertEqual(order.approval_status, "requested")

    def test_the_accountant_confirms_a_bank_transfer_which_funds_the_advance_request(self):
        order = self.make_quotable_order()
        order.write({"payment_method": "bank_transfer", "advance_mode": "percentage", "advance_value": 30})
        order.with_user(self.sales).action_send_quotation()
        request = order.payment_request_id
        payment = self.recorded_payment(order, "bank_transfer")
        self.assertEqual(request.state, "open")
        self.sign_in(self.accountant)

        self.call(MODEL_ACCOUNT_PAYMENT, POST, [payment.ids])

        self.assertEqual(request.state, "funded")
        self.assertEqual(order._latest_quotation().status, "accepted")

    def test_the_accountant_confirms_a_full_cash_advance_and_the_order_is_paid(self):
        order = self.sent_order()
        payment = self.recorded_payment(order, "cash")
        self.assertEqual(order.payment_status, "not_paid")
        self.sign_in(self.accountant)

        self.call(MODEL_ACCOUNT_PAYMENT, POST, [payment.ids])

        self.assertEqual(order.payment_status, "paid")

    def test_sales_cannot_confirm_a_payment_recorded_for_an_advance(self):
        order = self.sent_order()
        payment = self.recorded_payment(order, "cash")
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_ACCOUNT_PAYMENT, POST, [payment.ids])

        self.assertEqual(refusal[0], ACCESS_ERROR)
        self.assertEqual(
            (payment.state, order.payment_request_id.state, order.payment_status), ("draft", "open", "not_paid")
        )

    def test_sales_confirms_an_order_whose_advance_is_verified(self):
        order = self.sent_order()
        self.pay_advance(order)
        self.sign_in(self.sales)

        self.call(MODEL_SALE_ORDER, CONFIRM, [order.ids])

        self.assertEqual(order.order_status, "confirmed")

    def test_confirming_an_order_of_a_package_creates_its_confirmed_test_request(self):
        order = self.make_quotable_order([(self.package_product, 1)])
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        self.sign_in(self.sales)

        self.call(MODEL_SALE_ORDER, CONFIRM, [order.ids])

        request = order.test_request_id
        self.assertEqual(request.status, "confirmed")
        self.assertEqual(
            request.sample_ids.mapped("customer_sample_name"), order.sample_ids.mapped("customer_sample_name")
        )
        self.assertEqual(request.sample_ids.test_ids.parameter_id, self.parameter | self.other)

    def test_confirming_a_credit_customer_s_order_sent_without_an_advance_puts_it_on_credit(self):
        self.allow_credit()
        order = self.make_quotable_order()
        order.write({"source": "sales", "advance_method": "none", "user_id": self.head.id})
        order.with_user(self.head).action_send_quotation()
        self.assertEqual(order.payment_badge_status, "not_paid")
        self.sign_in(self.head)

        self.call(MODEL_SALE_ORDER, CONFIRM, [order.ids])

        self.assertTrue(order.on_credit)
        self.assertEqual(order.payment_badge_status, "on_credit")
        self.assertFalse(order.sudo().payment_request_ids)

    def test_an_order_whose_advance_is_unpaid_is_not_confirmed(self):
        order = self.sent_order()
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, CONFIRM, [order.ids])

        self.assertEqual(refusal, (USER_ERROR, "The customer must accept the quotation before the order is confirmed."))
        self.assertEqual(order.order_status, "claimed")
        self.assertFalse(order.test_request_id)

    def test_an_order_sent_without_an_advance_is_not_confirmed_once_its_customer_lost_the_credit(self):
        terms = self.allow_credit()
        order = self.make_quotable_order()
        order.advance_method = "none"
        order.with_user(self.head).action_send_quotation()
        order._latest_quotation()._accept()
        terms.allow_credit = False
        self.sign_in(self.sales)

        refusal = self.refusal(MODEL_SALE_ORDER, CONFIRM, [order.ids])

        message = (
            f"{self.customer.name} is not allowed to order on credit. Revise the quotation with an advance before "
            "confirming the order."
        )
        self.assertEqual(refusal, (USER_ERROR, message))
        self.assertEqual(order.order_status, "claimed")
        self.assertFalse(order.test_request_id)
