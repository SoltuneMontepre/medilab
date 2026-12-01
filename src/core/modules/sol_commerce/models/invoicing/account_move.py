from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command, Domain
from odoo.tools import format_date

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_MOVE,
    MODEL_PAYMENT_REQUEST,
    MODEL_QUOTATION,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_commerce.constants.notifications import EVENT_INVOICE_SENT
from odoo.addons.sol_commerce.constants.xml_ids import INVOICE_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_MIXIN
from odoo.addons.sol_laboratory.constants.notifications import VIETNAM_ZONE
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

if TYPE_CHECKING:
    from medilab_model_types import Model_account_move as AccountMoveBase
else:
    AccountMoveBase = object

BILLING_GROUP = "account.group_account_invoice"
ADMINISTRATOR_GROUP = "base.group_system"
VIETNAM = ZoneInfo(VIETNAM_ZONE)


# Hóa đơn
class AccountMove(models.Model, AccountMoveBase):
    # _name is required to add a mixin to an Odoo model. The audit mixin comes first so it wraps Odoo's write.
    _name = MODEL_ACCOUNT_MOVE
    _inherit = [MODEL_AUDIT_MIXIN, MODEL_ACCOUNT_MOVE]

    if not TYPE_CHECKING:
        # advance, final or adjustment; empty on journal entries that are not laboratory invoices.
        invoice_kind = fields.Selection(
            [("advance", "Advance"), ("final", "Final"), ("adjustment", "Adjustment")],
            string="Invoice Kind",
        )
        # The order this invoice bills. Empty until orders are installed; the sale lines still link the invoice.
        order_id = fields.Many2one(MODEL_SALE_ORDER, string="Order", index=True, ondelete="restrict")
        # Request whose payment triggered this invoice.
        payment_request_id = fields.Many2one(MODEL_PAYMENT_REQUEST, ondelete="restrict", index=True, copy=False)
        # The posted invoice a raising adjustment adds to.
        adjusted_invoice_id = fields.Many2one(
            MODEL_ACCOUNT_MOVE, string="Adjusted Invoice", ondelete="restrict", index=True
        )
        # Raising adjustments of this invoice.
        raising_adjustment_ids = fields.One2many(
            MODEL_ACCOUNT_MOVE, "adjusted_invoice_id", string="Raising Adjustments"
        )
        # What is still owed: the residual, minus posted lowering adjustments, plus posted raising ones.
        amount_owed = fields.Monetary(compute="_compute_amount_owed", currency_field="currency_id")
        # Posted final invoice or raising adjustment whose due date in Vietnam has passed and that is not fully paid.
        is_overdue = fields.Boolean(compute="_compute_is_overdue", search="_search_is_overdue")
        # When the invoice first went to the customer: by email, or with its quotation for an advance invoice.
        sent_at = fields.Datetime(compute="_compute_sent_at", store=True, copy=False)

    @api.depends("is_move_sent", "state", "invoice_kind")
    def _compute_sent_at(self):
        for move in self:
            sent = move.is_move_sent or (move.invoice_kind == "advance" and move.state == "posted")
            move.sent_at = move.sent_at or (sent and fields.Datetime.now())

    @api.depends(
        "amount_residual",
        "invoice_kind",
        "move_type",
        "reversal_move_ids.amount_residual",
        "reversal_move_ids.state",
        "reversal_move_ids.invoice_kind",
        "raising_adjustment_ids.amount_residual",
        "raising_adjustment_ids.state",
    )
    def _compute_amount_owed(self):
        for move in self:
            if move.move_type != "out_invoice" or move.invoice_kind not in ("advance", "final"):
                move.amount_owed = move.amount_residual
                continue
            lowering = move.reversal_move_ids.filtered(
                lambda refund: bool(
                    refund.state == "posted" and refund.invoice_kind == "adjustment" and refund.amount_residual
                )
            )
            raises = move.raising_adjustment_ids.filtered(lambda invoice: invoice.state == "posted")
            # A reconciled credit note is already in amount_residual. Only an open one is subtracted here.
            move.amount_owed = (
                move.amount_residual
                - sum(refund.amount_residual for refund in lowering)
                + sum(invoice.amount_residual for invoice in raises)
            )

    def _compute_is_overdue(self):
        today = datetime.now(VIETNAM).date()
        for move in self:
            move.is_overdue = bool(
                move.move_type == "out_invoice"
                and move.state == "posted"
                and move.invoice_kind in ("final", "adjustment")
                and move.payment_state in ("not_paid", "partial")
                and move.invoice_date_due
                and move.invoice_date_due < today
            )

    def _search_is_overdue(self, operator, value):
        today = datetime.now(VIETNAM).date()
        overdue = Domain(
            [
                ("move_type", "=", "out_invoice"),
                ("state", "=", "posted"),
                ("invoice_kind", "in", ("final", "adjustment")),
                ("payment_state", "in", ("not_paid", "partial")),
                ("invoice_date_due", "<", today),
            ]
        )
        wanted = bool(value) if operator == "=" else not bool(value)
        if operator not in ("=", "!="):
            return NotImplemented
        return overdue if wanted else ~overdue

    def action_send_invoice(self):
        """Email the posted invoice PDF once. A second call keeps the same message."""
        self.ensure_one()
        self._check_billing()
        if self.state != "posted" or not self.invoice_kind:
            raise UserError(self.env._("Only a posted invoice can be emailed."))
        key = f"invoice:{self.id}:sent"
        existing = self.env["mail.message"].sudo().search([("notification_key", "=", key)], limit=1)
        if existing:
            return existing
        pdf, _report_type = self.env["ir.actions.report"].sudo()._render_qweb_pdf(INVOICE_REPORT, self.ids)
        attachment = self.env["ir.attachment"].create(
            {
                "name": f"{self.name or 'invoice'}.pdf",
                "raw": pdf,
                "res_model": self._name,
                "res_id": self.id,
                "mimetype": "application/pdf",
            }
        )
        self.is_move_sent = True
        return self.env["mail.message"].raise_event(
            EVENT_INVOICE_SENT,
            self,
            key,
            lambda env: env._("Invoice %(name)s is attached.", name=self.name or ""),
            subject=self.name,
            partners=self.partner_id,
            attachments=attachment,
        )

    def _email_facts(self):
        """The invoice number, the amount still due and its due date, as a customer's email sums them up."""
        self.ensure_one()
        facts = [
            (self.env._("Invoice number"), self.name or ""),
            (self.env._("Amount due"), self.currency_id.format(self.amount_residual)),
        ]
        if self.invoice_date_due:
            facts.append((self.env._("Due date"), format_date(self.env, self.invoice_date_due)))
        return facts

    def _invoice_paid_hook(self):
        result = super()._invoice_paid_hook()
        quotations = self.env[MODEL_QUOTATION].sudo().search([("advance_invoice_id", "in", self.ids)])
        for quotation in quotations:
            quotation._accept_payment()
        return result

    def _check_posted_laboratory_invoices(self):
        if self.filtered(lambda move: bool(move.invoice_kind) and move.state == "posted"):
            raise UserError(self.env._("A posted invoice cannot be edited. Correct it with an adjustment invoice."))

    def button_draft(self):
        self._check_posted_laboratory_invoices()
        self.sudo().origin_payment_id._check_verified_request_reversal()
        return super().button_draft()

    def button_cancel(self):
        self._check_posted_laboratory_invoices()
        self.sudo().origin_payment_id._check_verified_request_reversal()
        return super().button_cancel()

    def action_post(self):
        if self.filtered("invoice_kind"):
            self._check_billing()
        return super().action_post()

    def action_adjust(self, difference):
        """Post an adjustment of the signed difference. A negative difference is a credit note."""
        self.ensure_one()
        self._check_billing()
        if self.state != "posted" or self.move_type != "out_invoice" or self.invoice_kind not in ("advance", "final"):
            raise UserError(self.env._("Only a posted advance or final invoice can be adjusted."))
        if not difference:
            raise UserError(self.env._("An adjustment needs a difference."))
        self.env.cr.execute("SELECT id FROM account_move WHERE id = %s FOR UPDATE", (self.id,))
        if difference < 0:
            move = self._create_lowering_adjustment(abs(difference))
        else:
            move = self._create_raising_adjustment(difference)
        move.action_post()
        if difference < 0:
            self._reconcile_adjustment(move)
        return move

    @api.model
    def _has_to_be_paid(self):
        # A MediLab invoice is paid through its own PayOS and bank transfer card, not Odoo's payment providers.
        return not self.invoice_kind and super()._has_to_be_paid()

    def _portal_payos_available(self):
        """Whether this customer may start PayOS. Credentials stay on the server."""
        provider = self.env.ref("sol_commerce.payment_provider_payos", raise_if_not_found=False)
        method = self.env.ref("sol_commerce.payment_method_payos_qr", raise_if_not_found=False)
        if not provider or not method:
            return False
        provider = provider.sudo()
        method = method.sudo()
        return bool(provider.is_published and method.active)

    def action_print_invoice(self):
        self._check_billing()
        return self.env.ref(INVOICE_REPORT).report_action(self)

    def _is_issued_laboratory_invoice(self):
        self.ensure_one()
        return bool(self.invoice_kind) and self.state == "posted"

    def _get_invoice_pdf_proforma(self):
        # Odoo downloads a posted invoice without a stored PDF as a pro forma one. A posted laboratory invoice is
        # downloaded as the invoice it is, printed as the accountant prints it.
        self.ensure_one()
        if not self._is_issued_laboratory_invoice():
            return super()._get_invoice_pdf_proforma()
        content, _report_type = self.env["ir.actions.report"]._render_qweb_pdf(INVOICE_REPORT, self.ids)
        return {"filename": self._get_invoice_report_filename(), "filetype": "pdf", "content": content}

    def _get_invoice_legal_documents(self, filetype, allow_fallback=False):
        documents = super()._get_invoice_legal_documents(filetype, allow_fallback=allow_fallback)
        self._audit_legal_documents(documents)
        return documents

    def _get_invoice_legal_documents_all(self, allow_fallback=False):
        documents = super()._get_invoice_legal_documents_all(allow_fallback=allow_fallback)
        self._audit_legal_documents(documents)
        return documents

    def _audit_legal_documents(self, documents):
        # Odoo reads an invoice's legal documents only to serve them: from the portal, the Download action and the
        # export of journal entries.
        if documents:
            self._audit("download", ", ".join(document["filename"] for document in documents))

    def _report_paid_amount(self):
        self.ensure_one()
        return self.currency_id.round(self.amount_total - self.amount_residual)

    def _check_billing(self):
        if self.env.su or self.env.user.has_group(BILLING_GROUP) or self.env.user.has_group(ADMINISTRATOR_GROUP):
            return
        raise AccessError(self.env._("Only the accountant can post, adjust or print an invoice."))

    def _create_lowering_adjustment(self, amount):
        return self.env[MODEL_ACCOUNT_MOVE].create(
            {
                "move_type": "out_refund",
                "invoice_kind": "adjustment",
                "partner_id": self.partner_id.id,
                "currency_id": self.currency_id.id,
                "order_id": self.order_id.id,
                "reversed_entry_id": self.id,
                "invoice_date": fields.Date.context_today(self),
                "invoice_line_ids": [Command.create(self._adjustment_line_values(amount))],
            }
        )

    def _create_raising_adjustment(self, amount):
        return self.env[MODEL_ACCOUNT_MOVE].create(
            {
                "move_type": "out_invoice",
                "invoice_kind": "adjustment",
                "partner_id": self.partner_id.id,
                "currency_id": self.currency_id.id,
                "order_id": self.order_id.id,
                "adjusted_invoice_id": self.id,
                "invoice_date": fields.Date.context_today(self),
                "invoice_line_ids": [Command.create(self._adjustment_line_values(amount))],
            }
        )

    def _reconcile_adjustment(self, refund):
        refund_lines = refund.line_ids.filtered(
            lambda line: line.account_type == "asset_receivable" and not line.reconciled
        )
        invoice_lines = self.line_ids.filtered(
            lambda line: line.account_type == "asset_receivable" and not line.reconciled
        )
        if refund_lines and invoice_lines:
            (refund_lines + invoice_lines).reconcile()

    def _adjustment_line_values(self, amount):
        # The difference follows the taxes of the invoice lines it corrects.
        taxes = self.invoice_line_ids.filtered(lambda line: line.display_type == "product").tax_ids
        return {
            "name": self.env._("Adjustment of %s", self.name or self.env._("invoice")),
            "quantity": 1,
            "price_unit": amount,
            "tax_ids": [Command.set(persisted_ids(taxes))],
        }
