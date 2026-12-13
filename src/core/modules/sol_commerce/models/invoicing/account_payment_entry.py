from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT
from odoo.addons.sol_commerce.models.invoicing.account_payment import JOURNAL_TYPE

if TYPE_CHECKING:
    from medilab_model_types import Model_account_payment as AccountPaymentBase
else:
    AccountPaymentBase = object


# Phiếu thu: what the accountant's payment form fills in from the request, invoice and method of the payment.
class AccountPaymentEntry(models.Model, AccountPaymentBase):
    _inherit = MODEL_ACCOUNT_PAYMENT

    def action_open_payment_rejection(self):
        self.ensure_one()
        self.check_access("write")
        self._check_billing()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_commerce.action_payment_reject")
        action["context"] = {"default_payment_id": self.id}
        return action

    @api.onchange("payment_request_id")
    def _onchange_payment_request_id(self):
        request = self.payment_request_id.sudo()
        if not request:
            return
        self.partner_id = request.partner_id
        self.currency_id = request.currency_id
        self.amount = max(request.currency_id.round(request.remaining_amount - request.pending_amount), 0)
        self.memo = request.quotation_id.code

    @api.onchange("invoice_ids")
    def _onchange_invoice_ids(self):
        invoices = self.invoice_ids
        if not invoices:
            return
        self.partner_id = invoices.partner_id[:1]
        self.currency_id = invoices.currency_id[:1]
        self.amount = sum(invoices.mapped("amount_residual"))
        self.memo = ", ".join(name for name in invoices.mapped("name") if name)

    @api.depends("method")
    def _compute_journal_id(self):
        """A draft cash or transfer payment goes to the company's journal of that kind. PayOS keeps its own journal."""
        super()._compute_journal_id()
        for payment in self.filtered(lambda p: p.state == "draft" and p.method in ("cash", "bank_transfer")):
            journal_type = JOURNAL_TYPE.get(payment.method or "")
            if not journal_type:
                continue
            company = payment.company_id or self.env.company
            journal = self.env["account.journal"].search(
                [("type", "=", journal_type), ("company_id", "=", company.id)], limit=1
            )
            if journal:
                payment.journal_id = journal
