from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_READER_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleTestReportBase
else:
    SampleTestReportBase = object


# Mẫu: the test report of the sample's request.
class SampleTestReport(models.Model, SampleTestReportBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # Latest version of the report of the sample's request; empty until the request has one.
        report_id = fields.Many2one(
            MODEL_TEST_REPORT,
            string="Test Report",
            compute="_compute_report_id",
            compute_sudo=True,
            groups=TEST_REPORT_READER_GROUP,
        )

    @api.depends("request_id.report_ids.version")
    def _compute_report_id(self):
        for sample in self:
            sample.report_id = sample.request_id.report_ids.sorted("version")[-1:]

    def action_open_report(self):
        """The latest report of the sample's request."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": MODEL_TEST_REPORT,
            "res_id": self.report_id.id,
            "views": [(False, "form")],
        }
