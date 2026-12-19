from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestSendBase
else:
    SampleTestSendBase = object


# Chỉ Tiêu Của Mẫu: the tester sends the entered result for approval from the test itself.
class SampleTestSend(models.Model, SampleTestSendBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # The reported result the tester entered and has not sent for approval yet; empty when there is none.
        result_to_send_id = fields.Many2one(MODEL_TEST_RESULT, compute="_compute_result_to_send_id")
        # True when the current user may sign the result off to send it for approval.
        can_send_result = fields.Boolean(compute="_compute_result_to_send_id")

    @api.depends_context("uid")
    @api.depends("result_ids.status", "result_ids.is_reported", "result_ids.is_replaced", "status")
    def _compute_result_to_send_id(self):
        for test in self:
            result = test.result_ids.filtered(lambda result: result.is_reported and result.status == "none")[:1]
            test.result_to_send_id = result
            test.can_send_result = bool(result) and result.approval_can_sign

    def action_send_result(self):
        """Open the signing of the entered result, as its Send for Approval does."""
        self.ensure_one()
        return self.result_to_send_id.with_context(review_signature=True).action_request_sign()
