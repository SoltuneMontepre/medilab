from typing import TYPE_CHECKING

from odoo import api, models
from odoo.tools.misc import formatLang

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT
from odoo.addons.sol_commerce.constants.tasks import PAYMENT_REVIEW_ACTION, PAYMENT_REVIEW_TRIGGER
from odoo.addons.sol_commerce.models.invoicing.account_move import ADMINISTRATOR_GROUP, BILLING_GROUP
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TASK_TYPE
from odoo.addons.sol_laboratory.services.staff_language import staff_env
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_account_payment as AccountPaymentBase
else:
    AccountPaymentBase = object

# Methods the accountant confirms by checking the bank account or the cash box.
REVIEWED_METHODS = ("bank_transfer", "cash")
# Fields the review task's name shows.
REVIEW_NAME_FIELDS = {"amount", "currency_id", "memo", "partner_id"}


# Phiếu thu: the task that asks the accountant to confirm a cash or transfer payment someone else recorded, or an online
# transfer held for review, done once they confirm or reject it, and the note that tells the salesperson a payment of
# the customer is verified.
class AccountPaymentTask(models.Model, AccountPaymentBase):
    _inherit = MODEL_ACCOUNT_PAYMENT

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        payments._create_review_task()
        return payments

    def write(self, vals):
        result = super().write(vals)
        if REVIEW_NAME_FIELDS & set(vals):
            # The review task names the payment as it is now, such as the amount the accountant corrected.
            tasks = self.env[MODEL_TASK].sudo()
            for payment in self.sudo():
                tasks._system_tasks_of(payment, PAYMENT_REVIEW_ACTION).write({"name": payment._review_task_name()})
        return result

    def action_post(self):
        result = super().action_post()
        self.env[MODEL_TASK]._close_for_document(self, PAYMENT_REVIEW_ACTION)
        return result

    def action_reject_payment(self):
        # Rejecting cancels the payment, which would cancel the task; the review is done.
        self.env[MODEL_TASK]._close_for_document(self, PAYMENT_REVIEW_ACTION)
        return super().action_reject_payment()

    def _finish_collection(self):
        super()._finish_collection()
        self._tell_sales_payment_verified()

    def _tell_sales_payment_verified(self):
        """Post on the order, to its salesperson, that a payment of the customer is verified: paid online, which PayOS
        verified, or in cash or by transfer, which the accountant confirmed. Nobody is told of their own confirmation."""
        for payment in self.sudo():
            order = payment.payment_request_id.order_id or payment.invoice_ids.order_id[:1]
            salesperson = order.user_id
            own_confirmation = payment.method != "online" and payment.reviewed_by_id == salesperson
            if not salesperson or own_confirmation:
                continue
            env = staff_env(self.env, salesperson)
            values = {
                "customer": order.customer_id.name,
                "amount": formatLang(env, payment.amount, currency_obj=payment.currency_id),
                "order": order.name,
            }
            if payment.method == "online":
                body = env._("%(customer)s paid %(amount)s online for order %(order)s; PayOS verified it.", **values)
            else:
                body = env._(
                    "%(accountant)s confirmed the payment of %(amount)s from %(customer)s for order %(order)s.",
                    accountant=payment.reviewed_by_id.name,
                    **values,
                )
            order.message_post(body=body, partner_ids=salesperson.partner_id.ids, subtype_xmlid="mail.mt_comment")

    def action_cancel(self):
        result = super().action_cancel()
        self.env[MODEL_TASK]._cancel_for_document(self, PAYMENT_REVIEW_ACTION)
        return result

    def unlink(self):
        self.env[MODEL_TASK]._cancel_for_document(self, PAYMENT_REVIEW_ACTION)
        return super().unlink()

    def _create_review_task(self):
        """Put each pending payment the accountant must confirm in their queue, once: a cash or transfer payment the
        person who recorded it, a salesperson or the customer on the portal, cannot confirm, and an online transfer held
        for review because it came late or for an earlier request."""
        user = self.env.user
        reviewer = user.has_group(BILLING_GROUP) or user.has_group(ADMINISTRATOR_GROUP)
        tasks = self.env[MODEL_TASK].sudo()
        for payment in self.sudo().filtered(lambda item: item.state == "draft"):
            held = bool(payment.collection_review)
            recorded = payment.method in REVIEWED_METHODS and not reviewer
            if (held or recorded) and not tasks._system_tasks_of(payment, PAYMENT_REVIEW_ACTION):
                tasks._create_for_event(PAYMENT_REVIEW_TRIGGER, payment, name=payment._review_task_name())

    @api.depends("state", "memo", "payment_request_id", "invoice_ids")
    def _compute_display_name(self):
        """A draft payment has no number, so the breadcrumb and links name it by its reference instead of 'Draft
        Payment'."""
        super()._compute_display_name()
        for payment in self.filtered(lambda item: item.state == "draft" and bool(item.id)):
            code = payment._document_code()
            if code:
                payment.display_name = code

    def _document_code(self):
        """What identifies this payment in the task list's Related Record chip. A draft payment's own name is the
        same generic label for all of them, so it gives its number once posted and otherwise the reference the
        accountant looks for: the memo, the payment request or the invoice it pays, then its id."""
        self.ensure_one()
        number = (self.name or "").strip()
        if self.state != "draft" and number and number != "/":
            return number
        reference = (
            (self.memo or "").strip() or self.payment_request_id.sudo().display_name or self.invoice_ids[:1].name or ""
        )
        ident = f"#{self.id}" if self.id else ""
        return f"{reference} {ident}".strip()

    def _review_task_name(self):
        """The review task's name in each language. A draft payment has no number yet; the name says what the
        accountant looks for in the bank account."""
        self.ensure_one()
        task_type = self.env[MODEL_TASK_TYPE].sudo().search([("trigger", "=", PAYMENT_REVIEW_TRIGGER)], limit=1)
        reference = self.memo or self.partner_id.name

        def name(lang):
            env = self.with_context(lang=lang).env
            amount = formatLang(env, self.amount, currency_obj=self.currency_id)
            return f"{task_type.with_env(env).name}: {reference}, {amount}"

        return in_every_language(self.env, name)
