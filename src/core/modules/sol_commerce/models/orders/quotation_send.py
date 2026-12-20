from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_SEND, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import (
    ADVANCE_FIXED,
    ADVANCE_FULL,
    ADVANCE_NONE,
    ADVANCE_PERCENTAGE,
)
from odoo.addons.sol_commerce.constants.settings import DEFAULT_PAYMENT_DEADLINE_DAYS, PAYMENT_DEADLINE_PARAMETER
from odoo.addons.sol_commerce.constants.xml_ids import ALL_ORDERS_GROUP, QUOTATION_REPORT
from odoo.addons.sol_commerce.models.orders.sale_order import QUOTATION_DIALOG
from odoo.addons.sol_laboratory.services.pdf_viewer_page import viewer_action

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_quotation_send as QuotationSendBase
else:
    QuotationSendBase = object


# Gửi Báo Giá: the prices, discounts and payment Sales sends the customer, and to whom.
class QuotationSend(models.TransientModel, QuotationSendBase):
    _name = MODEL_QUOTATION_SEND
    _description = "Send Quotation"

    if not TYPE_CHECKING:
        # The order whose quotation is sent.
        order_id = fields.Many2one(MODEL_SALE_ORDER, required=True, ondelete="cascade")
        # The customer the quotation is for, whose contacts may receive it.
        customer_id = fields.Many2one(related="order_id.customer_id")
        # The customer's address printed on the quotation.
        customer_address = fields.Char(string="Address", compute="_compute_customer_address")
        # The contact the quotation is sent to.
        partner_id = fields.Many2one(related="order_id.partner_id", readonly=False, string="To")
        # The contact's e-mail address and phone, which the quotation notice uses; changing them changes the contact.
        partner_email = fields.Char(
            string="E-mail", compute="_compute_partner_contact", inverse="_inverse_partner_email"
        )
        partner_phone = fields.Char(
            string="Phone", compute="_compute_partner_contact", inverse="_inverse_partner_phone"
        )
        # The parameters and packages quoted, with their prices and discounts.
        line_ids = fields.One2many(related="order_id.quoted_line_ids", readonly=False)
        # The order's currency, for the totals.
        currency_id = fields.Many2one(related="order_id.currency_id")
        # The quotation's totals before tax, of tax and with tax.
        tax_totals = fields.Json(related="order_id.tax_totals")
        # How much of the order the customer pays in advance, and when the rest is due.
        advance_mode = fields.Selection(related="order_id.advance_mode", readonly=False)
        advance_value = fields.Float(related="order_id.advance_value", readonly=False)
        balance_due = fields.Selection(related="order_id.balance_due", readonly=False)
        on_credit = fields.Boolean(related="order_id.on_credit")
        # What the customer has already paid on the order, which a revision counts toward its advance.
        paid_amount = fields.Monetary(string="Already Paid", compute="_compute_advance_due", currency_field="currency_id")
        # The advance the customer still pays after the quotation is sent.
        advance_due = fields.Monetary(string="Advance to Pay", compute="_compute_advance_due", currency_field="currency_id")
        # The moment the customer has to pay the advance, or accept the quotation without one, by.
        payment_deadline = fields.Datetime(required=True)
        # Editable preview of the email message sent to the contact with the quotation PDF.
        email_body = fields.Text(string="Email message", compute="_compute_email_body", readonly=False, store=True)
        # Filename of the PDF quotation attached to the email.
        attachment_name = fields.Char(string="Attachment", compute="_compute_attachment_name")

    @api.model
    def fields_get(self, allfields=None, attributes=None):
        fields = super().fields_get(allfields, attributes)
        if self.env.su or self.env.user.has_group(ALL_ORDERS_GROUP):
            return fields
        field = fields.get("advance_mode")
        if field and "selection" in field:
            field["selection"] = [choice for choice in field["selection"] if choice[0] != ADVANCE_NONE]
        return fields

    @api.depends("customer_id")
    def _compute_customer_address(self):
        for wizard in self:
            address = wizard.customer_id._display_address() if wizard.customer_id else ""
            wizard.customer_address = ", ".join(line.strip() for line in address.splitlines() if line.strip()) or False

    @api.depends("order_id", "order_id.quotation_ids")
    def _compute_attachment_name(self):
        for wizard in self:
            order = wizard.order_id
            if not order:
                wizard.attachment_name = False
                continue
            previous = order._latest_quotation()
            revision = previous.revision + 1 if previous else 1
            wizard.attachment_name = f"{order.name}-R{revision}.pdf"

    @api.depends(
        "order_id",
        "order_id.amount_total",
        "order_id.invoice_ids.payment_state",
        "line_ids.price_total",
        "advance_mode",
        "advance_value",
        "on_credit",
    )
    def _compute_advance_due(self):
        for wizard in self:
            order = wizard.order_id
            if not order:
                wizard.paid_amount = wizard.advance_due = 0
                continue
            paid = order._verified_order_amount()
            if wizard.on_credit or wizard.advance_mode == ADVANCE_NONE:
                advance = 0
            elif wizard.advance_mode == ADVANCE_FULL:
                advance = order.amount_total
            elif wizard.advance_mode == ADVANCE_PERCENTAGE:
                advance = order.amount_total * wizard.advance_value / 100.0
            elif wizard.advance_mode == ADVANCE_FIXED:
                advance = min(wizard.advance_value, order.amount_total)
            else:
                advance = 0
            wizard.paid_amount = paid
            wizard.advance_due = max(order.currency_id.round(advance - paid), 0)

    @api.depends("order_id", "partner_id", "payment_deadline", "advance_due")
    def _compute_email_body(self):
        for wizard in self:
            order = wizard.order_id
            if not order or not wizard.payment_deadline:
                wizard.email_body = False
                continue
            wizard.email_body = order._quotation_sent_text(order.name, wizard.advance_due, wizard.payment_deadline)

    @api.depends("partner_id", "partner_id.email", "partner_id.phone")
    def _compute_partner_contact(self):
        for wizard in self:
            wizard.partner_email = wizard.partner_id.email
            wizard.partner_phone = wizard.partner_id.phone

    def _inverse_partner_email(self):
        for wizard in self:
            if wizard.partner_id and (wizard.partner_email or False) != (wizard.partner_id.email or False):
                wizard.order_id.check_access("write")
                wizard.partner_id.sudo().email = wizard.partner_email

    def _inverse_partner_phone(self):
        for wizard in self:
            if wizard.partner_id and (wizard.partner_phone or False) != (wizard.partner_id.phone or False):
                wizard.order_id.check_access("write")
                wizard.partner_id.sudo().phone = wizard.partner_phone

    @api.onchange("advance_mode")
    def _onchange_advance_mode(self):
        # A percentage is never kept as an amount, nor an amount as a percentage.
        if self.advance_mode != self.order_id.advance_mode:
            self.advance_value = 0

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        order = self.env[MODEL_SALE_ORDER].browse(values.get("order_id"))
        if order and "advance_mode" in fields_list and not order.advance_mode and not order.on_credit:
            values["advance_mode"] = ADVANCE_FULL
        if not order or "payment_deadline" not in fields_list:
            return values
        now = fields.Datetime.now()
        # A revision gives the customer the same days to pay from its own sending as the first quotation did.
        deadline = False if order._latest_quotation() else order.payment_deadline
        if not deadline or deadline <= now:
            days = (
                self.env["ir.config_parameter"]
                .sudo()
                .get_int(PAYMENT_DEADLINE_PARAMETER, DEFAULT_PAYMENT_DEADLINE_DAYS)
            )
            deadline = now + timedelta(days=days)
        latest = order._latest_payment_deadline()
        if latest and latest > now:
            deadline = min(deadline, latest)
        values.setdefault("payment_deadline", deadline)
        return values

    def action_preview(self):
        """The quotation PDF as the customer would receive it now, in the viewer."""
        self.ensure_one()
        return viewer_action(self.env.ref(QUOTATION_REPORT), self.order_id)

    def action_send(self):
        self.ensure_one()
        if not self.payment_deadline or self.payment_deadline <= fields.Datetime.now():
            raise UserError(self.env._("Give a payment deadline that is still to come."))
        self.order_id.payment_deadline = self.payment_deadline
        # The order sends the quotation now instead of opening this dialog again.
        return self.order_id.with_context(
            **{QUOTATION_DIALOG: False, "medilab_quotation_email_body": self.email_body}
        ).action_send_quotation()
