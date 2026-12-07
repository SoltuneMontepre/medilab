from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT, MODEL_TEST_RESULT_REJECT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result_reject as TestResultRejectBase
else:
    TestResultRejectBase = object


# Từ Chối Kết Quả Thử Nghiệm
class TestResultReject(models.TransientModel, TestResultRejectBase):
    _name = MODEL_TEST_RESULT_REJECT
    _description = "Reject a Test Result"

    if not TYPE_CHECKING:
        # The result rejected.
        result_id = fields.Many2one(MODEL_TEST_RESULT, required=True, ondelete="cascade")
        # Sample, parameter and measurement of the result being rejected.
        result_summary = fields.Text(compute="_compute_result_summary")
        # The check that was shown to the tester when the result went for approval.
        result_warning = fields.Text(related="result_id.check_warning", compute_sudo=False)
        # Why the result is rejected; the person who entered it receives it.
        reason = fields.Text(required=True)

    @api.depends("result_id")
    @api.depends_context("lang")
    def _compute_result_summary(self):
        for step in self:
            step.result_summary = step.result_id._review_measurement() if step.result_id else False

    def action_reject(self):
        self.ensure_one()
        self.result_id.action_reject(self.reason)
        return {"type": "ir.actions.act_window_close"}
