from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_SEND

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_quotation_send as QuotationSendDetailsBase
else:
    QuotationSendDetailsBase = object


# Gửi Báo Giá: the request details Sales checks and completes before the payment step.
class QuotationSendDetails(models.TransientModel, QuotationSendDetailsBase):
    _inherit = MODEL_QUOTATION_SEND

    if not TYPE_CHECKING:
        # The name, address, tax ID, contact, phone and e-mail of the party the test report names.
        report_party_name = fields.Char(related="order_id.report_party_id.name", readonly=False, string="Report Party Name")
        report_party_address = fields.Text(
            related="order_id.report_party_id.address", readonly=False, string="Report Party Address"
        )
        report_party_vat = fields.Char(related="order_id.report_party_id.vat", readonly=False, string="Report Party Tax ID")
        report_party_contact = fields.Char(
            related="order_id.report_party_id.contact_name", readonly=False, string="Report Party Contact"
        )
        report_party_phone = fields.Char(related="order_id.report_party_id.phone", readonly=False, string="Report Party Phone")
        report_party_email = fields.Char(related="order_id.report_party_id.email", readonly=False, string="Report Party E-mail")
        # The same details of the party invoiced.
        invoice_party_name = fields.Char(related="order_id.invoice_party_id.name", readonly=False, string="Invoice Party Name")
        invoice_party_address = fields.Text(
            related="order_id.invoice_party_id.address", readonly=False, string="Invoice Party Address"
        )
        invoice_party_vat = fields.Char(related="order_id.invoice_party_id.vat", readonly=False, string="Invoice Party Tax ID")
        invoice_party_contact = fields.Char(
            related="order_id.invoice_party_id.contact_name", readonly=False, string="Invoice Party Contact"
        )
        invoice_party_phone = fields.Char(related="order_id.invoice_party_id.phone", readonly=False, string="Invoice Party Phone")
        invoice_party_email = fields.Char(related="order_id.invoice_party_id.email", readonly=False, string="Invoice Party E-mail")
        # The date the customer wants the results and whether the order is tested as priority, from the order.
        requested_date = fields.Date(related="order_id.requested_date")
        testing_speed = fields.Selection(
            [("standard", "Standard"), ("priority", "Priority")], compute="_compute_testing_speed"
        )
        # What the customer asks of the testing, kept on the order.
        testing_speed_note = fields.Text(related="order_id.testing_speed_note", readonly=False)
        testing_fields = fields.Char(related="order_id.testing_fields")
        purpose = fields.Text(related="order_id.purpose", readonly=False)
        return_untested = fields.Boolean(related="order_id.return_untested", readonly=False)
        return_note = fields.Text(related="order_id.return_note", readonly=False)
        report_language = fields.Selection(related="order_id.report_language", readonly=False)
        delivery_method = fields.Selection(related="order_id.delivery_method", readonly=False)
        delivery_address = fields.Text(related="order_id.delivery_address", readonly=False)
        printed_copies = fields.Integer(related="order_id.printed_copies", readonly=False)
        customer_note = fields.Text(related="order_id.customer_note", readonly=False)
        # The order's samples, with the names and amounts the customer states, the regulation and the retention.
        sample_ids = fields.One2many(related="order_id.sample_ids", readonly=False)

    @api.depends("order_id.priority")
    def _compute_testing_speed(self):
        for wizard in self:
            wizard.testing_speed = "priority" if wizard.order_id.priority else "standard"

    @api.model_create_multi
    def create(self, vals_list):
        # Creating keeps a related one2many's records but drops what was changed on them, so the samples' names and
        # amounts are written once the dialog exists.
        samples = [vals.pop("sample_ids", None) for vals in vals_list]
        wizards = super().create(vals_list)
        for wizard, commands in zip(wizards, samples, strict=True):
            if commands:
                wizard.write({"sample_ids": commands})
        return wizards
