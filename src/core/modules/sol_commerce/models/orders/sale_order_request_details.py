from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_list

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.models.orders.sale_order import QUOTATION_DIALOG
from odoo.addons.sol_laboratory.constants.models import MODEL_REQUEST_PARTY

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderRequestDetailsBase
else:
    SaleOrderRequestDetailsBase = object


# Đơn Hàng: the request details Sales confirms with the customer before sending the quotation.
class SaleOrderRequestDetails(models.Model, SaleOrderRequestDetailsBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # The party the test report names, with its address, tax ID, contact, phone and e-mail.
        report_party_id = fields.Many2one(MODEL_REQUEST_PARTY, string="On the Report", copy=False, ondelete="restrict")
        report_party_name = fields.Char(related="report_party_id.name", readonly=False, string="Report Party Name")
        report_party_address = fields.Text(
            related="report_party_id.address", readonly=False, string="Report Party Address"
        )
        report_party_vat = fields.Char(related="report_party_id.vat", readonly=False, string="Report Party Tax ID")
        report_party_contact = fields.Char(
            related="report_party_id.contact_name", readonly=False, string="Report Party Contact"
        )
        report_party_phone = fields.Char(related="report_party_id.phone", readonly=False, string="Report Party Phone")
        report_party_email = fields.Char(related="report_party_id.email", readonly=False, string="Report Party E-mail")
        # The party invoiced, with the same details; changed apart from the party on the report.
        invoice_party_id = fields.Many2one(
            MODEL_REQUEST_PARTY, string="On the Invoice", copy=False, ondelete="restrict"
        )
        invoice_party_name = fields.Char(related="invoice_party_id.name", readonly=False, string="Invoice Party Name")
        invoice_party_address = fields.Text(
            related="invoice_party_id.address", readonly=False, string="Invoice Party Address"
        )
        invoice_party_vat = fields.Char(related="invoice_party_id.vat", readonly=False, string="Invoice Party Tax ID")
        invoice_party_contact = fields.Char(
            related="invoice_party_id.contact_name", readonly=False, string="Invoice Party Contact"
        )
        invoice_party_phone = fields.Char(
            related="invoice_party_id.phone", readonly=False, string="Invoice Party Phone"
        )
        invoice_party_email = fields.Char(
            related="invoice_party_id.email", readonly=False, string="Invoice Party E-mail"
        )
        # Whether the order is tested as standard or priority, from the priority decision.
        testing_speed = fields.Selection(
            [("standard", "Standard"), ("priority", "Priority")], compute="_compute_testing_speed"
        )
        # What the customer says about the testing speed, such as why the results are needed early.
        testing_speed_note = fields.Text(string="Testing Speed Note")
        # What the customer has the samples tested for, such as an export declaration.
        purpose = fields.Text(string="Purpose of Testing")
        # True when the customer wants the sample material that is not tested back.
        return_untested = fields.Boolean(string="Return Untested Material")
        # What the customer asks about the return, such as who collects it.
        return_note = fields.Text()
        # Language the customer wants the report in.
        report_language = fields.Selection(
            [("vi", "Vietnamese"), ("en", "English"), ("bilingual", "Bilingual")], default="bilingual"
        )
        # How the report reaches the customer.
        delivery_method = fields.Selection(
            [("in_person", "In Person"), ("post", "By Post"), ("email", "By Email"), ("other", "Other")],
            string="Report Delivery",
            default="in_person",
        )
        # The address the report is delivered to, by post or by e-mail.
        delivery_address = fields.Text(string="Report Delivery Address")
        # How many printed copies of the report the customer wants.
        printed_copies = fields.Integer(default=1)
        # What else the customer asks the laboratory to mind.
        customer_note = fields.Text()
        # The testing fields of the ordered parameters' ways of testing, such as Hóa and Sinh.
        testing_fields = fields.Char(compute="_compute_testing_fields")

    @api.depends("priority")
    def _compute_testing_speed(self):
        for order in self:
            order.testing_speed = "priority" if order.priority else "standard"

    @api.depends(
        "order_line.parameter_method_id.method_id.field_id",
        "product_line_ids.parameter_method_id.method_id.field_id",
    )
    def _compute_testing_fields(self):
        for order in self:
            fields_ = order.order_line._way_lines().parameter_method_id.method_id.field_id
            order.testing_fields = format_list(self.env, fields_.sorted("name").mapped("name")) or False

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._ensure_request_parties()
        return orders

    def write(self, vals):
        changing_customer = "customer_id" in vals or "partner_id" in vals
        before = {order: order._party_values() for order in self} if changing_customer else {}
        res = super().write(vals)
        if changing_customer:
            self._follow_customer(before)
            self._ensure_request_parties()
        return res

    @api.onchange("customer_id", "partner_id")
    def _onchange_customer_fill_parties(self):
        for order in self:
            if not (order.customer_id or order.partner_id):
                continue
            values = order._party_values()
            mapping = {
                "name": values["name"],
                "address": values["address"],
                "vat": values["vat"],
                "contact": values["contact_name"],
                "phone": values["phone"],
                "email": values["email"],
            }
            for prefix in ("report_party", "invoice_party"):
                if not order[f"{prefix}_name"]:
                    for suffix, value in mapping.items():
                        order[f"{prefix}_{suffix}"] = value

    def action_fill_parties_from_customer(self):
        self.ensure_one()
        self.check_access("write")
        self._ensure_request_parties()
        values = self._party_values()
        for party in (self.report_party_id | self.invoice_party_id).sudo():
            party.write(values)

    def action_copy_report_party_to_invoice(self):
        self.ensure_one()
        self.check_access("write")
        self._ensure_request_parties()
        report = self.report_party_id.sudo()
        values = {
            name: report[name] for name in ("name", "address", "vat", "contact_name", "phone", "email")
        }
        self.invoice_party_id.sudo().write(values)

    def _party_values(self):
        """The details the order's parties take from its customer and contact."""
        self.ensure_one()
        return self.env[MODEL_REQUEST_PARTY]._values_of(self.customer_id or self.partner_id, self.partner_id)

    def _follow_customer(self, before):
        """A party still holding the details of the order's former customer takes those of the new one; a party Sales
        changed by hand is kept."""
        for order in self:
            old, new = before[order], order._party_values()
            if old == new:
                continue
            for party in (order.report_party_id | order.invoice_party_id).sudo():
                if all(party[name] == value for name, value in old.items()):
                    party.write(new)

    def action_send_quotation(self):
        # Ensure the parties and samples exist before validating or sending the quotation.
        self.check_access("write")
        self._ensure_request_parties()
        if self.env.context.get(QUOTATION_DIALOG):
            for order in self.filtered(lambda order: order.state == "draft"):
                order._assign_samples()
        return super().action_send_quotation()

    def _quotation_missing_field_errors(self, lines):
        return super()._quotation_missing_field_errors(lines) + self._request_details_errors()

    def _ensure_request_parties(self):
        """Give the order a party on the report and one on the invoice, both from its customer, when it has none.
        Whoever may edit the order creates them."""
        parties = self.env[MODEL_REQUEST_PARTY].sudo()
        for order in self:
            values = order._party_values()
            missing = {
                name: parties.create(values).id for name in ("report_party_id", "invoice_party_id") if not order[name]
            }
            if missing:
                order.sudo().write(missing)

    def _request_details_errors(self):
        """Why the quotation cannot be sent yet: the name or the address of the party on the report is missing."""
        self.ensure_one()
        party = self.report_party_id.sudo()
        missing = party._missing_for_report() if party else []
        if not missing:
            return []
        return [
            self.env._(
                "Complete the party on the report before sending the quotation: %s.", format_list(self.env, missing)
            )
        ]

    def _copy_invoice_party(self):
        """Make the order's invoices out to the party on the invoice Sales confirmed."""
        self.ensure_one()
        if not self.invoice_party_id:
            return
        invoices = self.env[MODEL_ACCOUNT_MOVE].sudo().search([("order_id", "=", self.id)]) | self.sudo().invoice_ids
        invoices.write({"invoice_party_id": self.invoice_party_id.id})

    def _test_request_details(self):
        """The request details as the test request keeps them, with its own copy of the party on the report."""
        self.ensure_one()
        party = self.report_party_id.sudo()
        return {
            "report_party_id": party.copy({"name": party.name}).id if party else False,
            "purpose": self.purpose,
            "return_untested": self.return_untested,
            "return_note": self.return_note,
            "delivery_address": self.delivery_address,
            "printed_copies": self.printed_copies,
            "customer_note": self.customer_note,
        }
