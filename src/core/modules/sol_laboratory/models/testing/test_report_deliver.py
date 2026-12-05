from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_REPORT_DELIVER

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report_deliver as TestReportDeliverBase
else:
    TestReportDeliverBase = object


# Ghi Nhận Giao Phiếu Kết Quả
class TestReportDeliver(models.TransientModel, TestReportDeliverBase):
    _name = MODEL_TEST_REPORT_DELIVER
    _description = "Record a Test Report Delivery"

    if not TYPE_CHECKING:
        # The report delivered.
        report_id = fields.Many2one(MODEL_TEST_REPORT, string="Report Number", required=True, ondelete="cascade")
        # How the report reaches the customer, as its request says.
        delivery_method = fields.Selection(related="report_id.delivery_method")
        # How to deliver when the method is other, or details such as the postal address.
        delivery_note = fields.Text(related="report_id.delivery_note")
        # The contact who receives the report.
        recipient_id = fields.Many2one(related="report_id.recipient_id")
        # The address an e-mailed report is sent to.
        recipient_email = fields.Char(related="report_id.recipient_id.email", string="Email")
        # Who received the report handed over, or the addressee of one posted; the receiving contact by default.
        received_by_name = fields.Char(
            string="Receiver", compute="_compute_received_by_name", store=True, readonly=False
        )
        # When the report was handed over or posted; now by default.
        delivered_at = fields.Datetime(default=fields.Datetime.now)

    @api.depends("report_id")
    def _compute_received_by_name(self):
        for wizard in self:
            wizard.received_by_name = wizard.report_id.recipient_id.name

    def action_confirm(self):
        self.ensure_one()
        report = self.report_id
        report.action_record_delivery(self.received_by_name, self.delivered_at)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "message": self.env._("%s is recorded as sent to the customer.", report.code),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
