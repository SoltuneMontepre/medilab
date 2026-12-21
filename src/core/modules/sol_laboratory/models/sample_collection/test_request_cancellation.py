from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_TEST_REQUEST,
    MODEL_TEST_REQUEST_CANCELLATION,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request_cancellation as TestRequestCancellationBase
else:
    TestRequestCancellationBase = object


# Hủy Yêu Cầu Thử Nghiệm
class TestRequestCancellation(models.TransientModel, TestRequestCancellationBase):
    _name = MODEL_TEST_REQUEST_CANCELLATION
    _description = "Cancel Test Request"

    if not TYPE_CHECKING:
        # The request to cancel.
        request_id = fields.Many2one(
            MODEL_TEST_REQUEST, string="Test Request", required=True, readonly=True, ondelete="cascade"
        )
        # The request's samples and their current statuses.
        sample_ids = fields.One2many(MODEL_SAMPLE, related="request_id.sample_ids", compute_sudo=False)

    def action_confirm(self):
        self.ensure_one()
        self.request_id._check_permission("cancel")
        # Cancelling is the lab head's permission, not editing the request, so the cancellation itself runs with full rights.
        self.request_id.sudo().action_cancel()
        return {"type": "ir.actions.act_window_close"}
