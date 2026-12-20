from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST, MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultChangeRequestBase
else:
    TestResultChangeRequestBase = object


# Kết Quả Thử Nghiệm: Request a Change shows only while a change request can be raised on the result.
class TestResultChangeRequest(models.Model, TestResultChangeRequestBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # Whether a change request can be raised on the result now: its process is completed, it is not replaced and no
        # change request on it is open.
        change_request_raisable = fields.Boolean(compute="_compute_change_request_raisable")

    @api.depends("status", "is_replaced", "replaces_id")
    def _compute_change_request_raisable(self):
        raisable = self.env[MODEL_CHANGE_REQUEST]._raisable_on(self)
        for result in self:
            result.change_request_raisable = result in raisable
