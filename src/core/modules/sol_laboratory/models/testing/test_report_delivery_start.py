from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_REPORT_DELIVERY_START
from odoo.addons.sol_laboratory.constants.tasks import START_DELIVERY_METHODS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report_delivery_start as TestReportDeliveryStartBase
else:
    TestReportDeliveryStartBase = object


# Bắt Đầu Giao Phiếu Kết Quả
class TestReportDeliveryStart(models.TransientModel, TestReportDeliveryStartBase):
    _name = MODEL_TEST_REPORT_DELIVERY_START
    _description = "Start Report Delivery"

    if not TYPE_CHECKING:
        # The issued report delivered.
        report_id = fields.Many2one(MODEL_TEST_REPORT, required=True, ondelete="cascade")
        # Number of the report, shown to people who cannot open reports.
        report_code = fields.Char(string="Report Number", compute="_compute_report_context", compute_sudo=True)
        # The customer of the report.
        customer_id = fields.Many2one("res.partner", compute="_compute_report_context", compute_sudo=True)
        # How the report reaches the recipient.
        delivery_method = fields.Selection(
            [("email", "By Email"), ("in_person", "In Person"), ("post", "By Post")], string="Method", required=True
        )
        # The contact who receives the report: the customer or one of its contacts.
        recipient_id = fields.Many2one(
            "res.partner",
            string="Recipient",
            required=True,
            domain="['|', ('id', '=', customer_id), ('parent_id', '=', customer_id)]",
        )
        # Where a posted report is sent.
        postal_address = fields.Text()
        # When the customer agreed to collect the report at the laboratory; optional.
        pickup_at = fields.Datetime(string="Pickup Appointment")

    @api.depends("report_id")
    def _compute_report_context(self):
        for wizard in self:
            report = wizard.report_id
            wizard.report_code = report.code
            wizard.customer_id = report.request_id.customer_id.partner_id.commercial_partner_id

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        report = self.env[MODEL_TEST_REPORT].browse(values.get("report_id")).sudo()
        if not report:
            return values
        request = report.request_id
        method = request.delivery_method
        values.setdefault("delivery_method", method if method in START_DELIVERY_METHODS else "in_person")
        values.setdefault("recipient_id", report.recipient_id.id)
        values.setdefault(
            "postal_address",
            request.delivery_note or request.delivery_address or report.recipient_id._display_address(),
        )
        return values

    @api.onchange("recipient_id")
    def _onchange_recipient_id(self):
        if self.delivery_method == "post" and self.recipient_id and not self.postal_address:
            self.postal_address = self.recipient_id._display_address()

    def action_start(self):
        self.ensure_one()
        self.report_id._start_delivery(
            self.delivery_method,
            self.recipient_id,
            note=self.postal_address if self.delivery_method == "post" else False,
            pickup_at=self.pickup_at,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self._started_message(),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _started_message(self):
        if self.delivery_method == "email":
            return self.env._("Report %s is e-mailed to its recipient and marked sent.", self.report_code)
        if self.delivery_method == "post":
            return self.env._(
                "The posting task of report %s waits in the queue of sample delivery staff.", self.report_code
            )
        return self.env._("Report %s waits for the customer to collect it at the laboratory.", self.report_code)
