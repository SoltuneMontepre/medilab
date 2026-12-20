from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_REPORT_REVIEW
from odoo.addons.sol_laboratory.constants.report_templates import REVIEWED_CANDIDATE_CONTEXT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report_review as TestReportReviewBase
else:
    TestReportReviewBase = object


# Xem Xét Phiếu Kết Quả: the prepared PDF shown to the lab head, who signs or rejects it from here.
class TestReportReview(models.TransientModel, TestReportReviewBase):
    _name = MODEL_TEST_REPORT_REVIEW
    _description = "Review a Test Report"

    if not TYPE_CHECKING:
        # The report reviewed.
        report_id = fields.Many2one(MODEL_TEST_REPORT, required=True, ondelete="cascade")
        # The prepared PDF waiting for review, shown on the screen.
        pdf = fields.Binary(compute="_compute_pdf", compute_sudo=True)
        # Whether the person may sign the report now.
        can_sign = fields.Boolean(related="report_id.approval_can_sign")
        # Whether the person may reject the report now.
        can_reject = fields.Boolean(related="report_id.approval_can_reject")
        # Whether the comparison basis must be confirmed before anyone signs.
        basis_unconfirmed = fields.Boolean(related="report_id.basis_unconfirmed")

    @api.depends("report_id")
    def _compute_pdf(self):
        for review in self:
            review.pdf = review.report_id._candidate().attachment_id.raw

    def action_sign(self):
        """Sign the PDF shown here, which is the one reviewed."""
        self.ensure_one()
        report = self.report_id.with_context(**{REVIEWED_CANDIDATE_CONTEXT: self.report_id._candidate().id})
        return report.action_request_sign()

    def action_reject(self):
        self.ensure_one()
        return self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_test_report_reject") | {
            "context": {"default_report_id": self.report_id.id}
        }
