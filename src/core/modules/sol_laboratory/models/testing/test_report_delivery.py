from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_REPORT_DELIVERY

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report_delivery as TestReportDeliveryBase
else:
    TestReportDeliveryBase = object


# Ghi Nhận Giao Báo Cáo
class TestReportDelivery(models.TransientModel, TestReportDeliveryBase):
    _name = MODEL_TEST_REPORT_DELIVERY
    _description = "Record a Report Delivery"

    if not TYPE_CHECKING:
        # The report delivered.
        report_id = fields.Many2one(MODEL_TEST_REPORT, required=True, ondelete="cascade")
        # How the report reaches the customer, as its request says.
        delivery_method = fields.Selection(related="report_id.delivery_method")
        # Who received the report handed over in person or sent by post.
        received_by = fields.Char(string="Received By")
        # When the report was handed over or posted.
        delivered_at = fields.Datetime(string="Delivered At", default=fields.Datetime.now)
        # What recording the delivery does, shown before it is confirmed.
        notice = fields.Text(compute="_compute_notice")

    @api.depends("report_id")
    def _compute_notice(self):
        for dialog in self:
            report = dialog.report_id.sudo()
            if report.delivery_method == "email":
                dialog.notice = self.env._(
                    "Recording the delivery emails the PDF of %(report)s to %(recipient)s and marks it sent to the "
                    "customer.",
                    report=report.code,
                    recipient=report.recipient_id.display_name,
                )
            else:
                dialog.notice = self.env._(
                    "Recording the delivery marks %(report)s sent to the customer. You can revoke it until the "
                    "report is replaced.",
                    report=report.code,
                )

    def action_confirm(self):
        self.ensure_one()
        if self.delivery_method == "email":
            self.report_id.action_record_delivery()
        elif not (self.received_by or "").strip():
            raise UserError(self.env._("Say who received the report."))
        else:
            self.report_id.action_record_delivery(self.received_by, self.delivered_at)
        return {"type": "ir.actions.act_window_close"}
