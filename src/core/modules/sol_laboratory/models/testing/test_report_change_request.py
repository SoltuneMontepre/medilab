from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST, MODEL_TEST_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportChangeRequestBase
else:
    TestReportChangeRequestBase = object


# Phiếu Kết Quả: Request a Change shows only while a change request can be raised on the report.
class TestReportChangeRequest(models.Model, TestReportChangeRequestBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # Whether a change request can be raised on the report now: it is current and no change request on it is open.
        change_request_raisable = fields.Boolean(compute="_compute_change_request_raisable")

    @api.depends("status")
    def _compute_change_request_raisable(self):
        raisable = self.env[MODEL_CHANGE_REQUEST]._raisable_on(self)
        for report in self:
            report.change_request_raisable = report in raisable
