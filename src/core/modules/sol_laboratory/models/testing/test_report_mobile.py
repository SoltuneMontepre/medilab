from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import AccessError

from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ACTIONS_REPORT,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_CANDIDATE,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.report_templates import REVIEWED_CANDIDATE_CONTEXT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.models.testing.test_report import ISSUED_STATUSES, OPEN_STATUSES
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportMobileBase
else:
    TestReportMobileBase = object


# Phiếu Kết Quả: what Medilab Mobile reads and does with test reports, with the person's rights: viewing the PDF,
# signing a report with confirmation, and rejecting one with its reason and the results to check again.
class TestReportMobile(models.Model, TestReportMobileBase):
    _name = MODEL_TEST_REPORT
    _inherit = MODEL_TEST_REPORT

    @api.model
    def _mobile_waiting(self):
        """The test reports waiting for the person's signature, oldest first.
        Whether they may sign is computed, so the reports are filtered after searching."""
        return self.search([("status", "in", OPEN_STATUSES)], order="id").filtered("approval_can_sign")

    @api.model
    def _mobile_awaiting(self, offset, limit):
        """A page of the reports waiting for the person, and whether another page follows."""
        waiting = self._mobile_waiting()
        return waiting[offset : offset + limit], len(waiting) > offset + limit

    @api.model
    def _may_sign_awaiting(self):
        """Whether test reports can wait for the person's signature: they may sign reports and hold the role of a level
        of the reports' signing chain."""
        roles = self.env[MODEL_PERSON]._current().sudo().role_ids
        return self._has_permission("sign") and any(level.role_id in roles for level in self._approval_chain().level_ids)

    def _mobile_values(self):
        """The test reports as Medilab Mobile lists them."""
        customer_visible = self.env[MODEL_SAMPLE]._customer_visible()
        can_read_requests = self.env[MODEL_TEST_REQUEST]._has_permission("read")
        languages = dict(self._fields["language"]._description_selection(self.env))
        statuses = dict(self._fields["status"]._description_selection(self.env))
        return [
            {
                "id": report.id,
                "code": report.code or "",
                "title": report.display_name or "",
                "request": report.sudo().request_id.code or "",
                "request_id": report.sudo().request_id.id if can_read_requests else None,
                "customer": (report.sudo().request_id.customer_id.display_name or "") if customer_visible else None,
                "version": report.version,
                "language": report.language,
                "language_label": languages.get(report.language or "", ""),
                "status": report.status,
                "status_label": statuses.get(report.status or "", ""),
                "issued_at": api_datetime(report.issued_at),
            }
            for report in self
        ]

    def _mobile_detail(self):
        """The test report with its printed results and what the person may do with it, as the web's form shows them."""
        self.ensure_one()
        can_read_results = self.env[MODEL_TEST_RESULT]._has_permission("read")
        can_read_candidates = self.env[MODEL_TEST_REPORT_CANDIDATE]._has_permission("read")
        candidate = (
            self._candidate() if can_read_results and can_read_candidates else self.env[MODEL_TEST_REPORT_CANDIDATE]
        )
        results = self.result_ids.sorted("id") if can_read_results else self.env[MODEL_TEST_RESULT]
        conclusions = dict(results._fields["conclusion"]._description_selection(self.env))
        result_statuses = dict(results._fields["status"]._description_selection(self.env))
        return {
            **self._mobile_values()[0],
            "digital_signing_pending": bool(self.digital_signing_pending),
            "can_view_pdf": self.status in ISSUED_STATUSES or can_read_results,
            "candidate_id": candidate.id or None,
            "rejection_reason": self._approval_rejection_reason(),
            "results": [
                {
                    "id": result.id,
                    "sample_test_id": result.sample_test_id.id,
                    "code": result.sudo().sample_id.code or "",
                    "parameter": result.parameter_id.display_name or "",
                    "value_display": result._mobile_value(),
                    "conclusion": result.conclusion or None,
                    "conclusion_label": conclusions.get(result.conclusion or "", ""),
                    "status": result.status,
                    "status_label": result_statuses.get(result.status or "", ""),
                    "entered_by": result.sudo().entered_by_id.name or "",
                }
                for result in results
            ],
            "actions": {
                "sign": self.status in OPEN_STATUSES and self.approval_can_sign,
                "reject": self.status in OPEN_STATUSES and self.approval_can_reject,
            },
        }

    def _mobile_pdf(self):
        """The report's PDF to read or review, with the person's rights: its stored PDF once issued, the prepared
        candidate PDF waiting for review when one exists and the person reads prepared PDFs, or the built-in report
        marked as a draft while _digital_signing_draft() is true."""
        self.ensure_one()
        report_action = self.env.ref(TEST_REPORT_REPORT)
        try:
            if self.status in ISSUED_STATUSES and self.attachment_id:
                self.check_access("read")
                pdf = bytes(self.attachment_id.raw or b"")
                filename = self.attachment_id.name or self._digital_signing_filename()
            else:
                # An unissued report prints results that are not released yet, so reading it requires result access.
                self.env[MODEL_TEST_RESULT].check_access("read")
                candidate = self._candidate()
                if candidate and self.env[MODEL_TEST_REPORT_CANDIDATE]._has_permission("read"):
                    self.check_access("read")
                    candidate.with_env(self.env).check_access("read")
                    attachment = candidate.sudo().attachment_id
                    pdf = bytes(attachment.raw or b"")
                    filename = attachment.name or self._digital_signing_filename()
                else:
                    pdf, _report_type = (
                        self.env[MODEL_IR_ACTIONS_REPORT]
                        .with_context(force_report_rendering=True)
                        ._render_qweb_pdf(TEST_REPORT_REPORT, self.ids)
                    )
                    filename = self._digital_signing_filename()
        except AccessError as error:
            raise LaboratoryFileError(PERMISSION_DENIED, error.args[0]) from error
        report_action._audit_download(self.ids)
        return pdf, filename

    def _sign_from_phone(self, candidate_id=None):
        """Sign the report as the web's form does, naming the prepared PDF the signer reviewed when given."""
        self.ensure_one()
        report = self.with_context(**{REVIEWED_CANDIDATE_CONTEXT: candidate_id}) if candidate_id is not None else self
        try:
            report.action_sign()
        except AccessError as error:
            raise LaboratoryFileError(PERMISSION_DENIED, error.args[0]) from error

    def _reject_from_phone(self, reason, result_ids):
        """Reject the report with the reason and the printed results to check again."""
        self.ensure_one()
        try:
            self.action_reject(reason, result_ids)
        except AccessError as error:
            raise LaboratoryFileError(PERMISSION_DENIED, error.args[0]) from error
