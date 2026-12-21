from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_DOCUMENT_LOCK,
    MODEL_JOB_ITEM,
    MODEL_PERSON,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_SIGNING_TRANSACTION,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.signing import DIGITAL_SIGNING_JOB, LAB_HEAD_ROLE
from odoo.addons.sol_laboratory.models.testing.test_report_issue import PENDING_SIGNING
from odoo.addons.sol_laboratory.services.signing_confirmation import SigningConfirmationRequired
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import REFUSAL, VnptSmartcaExpired

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportSigningFallbackBase
else:
    TestReportSigningFallbackBase = object

# Statuses of a queued signing item the job would still try, or gave up on until someone retries it.
OPEN_ITEM_STATUSES = ("pending", "failed")


# Phiếu Kết Quả: the lab head's signature of a report goes to VNPT SmartCA without a signing code; when VNPT SmartCA
# cannot sign, a code of the lab head's signing authenticator issues the report with its MediLab signatures instead.
class TestReportSigningFallback(models.Model, TestReportSigningFallbackBase):
    _name = MODEL_TEST_REPORT
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # True when the current user may issue the report, whose digital signing VNPT SmartCA failed, with a code of
        # their signing authenticator.
        can_issue_with_signing_code = fields.Boolean(compute="_compute_can_issue_with_signing_code")

    @api.depends("status", "document_version")
    @api.depends_context("uid")
    def _compute_can_issue_with_signing_code(self):
        person = self.env[MODEL_PERSON]._current()
        may_sign = bool(person) and self._has_permission("sign")
        for report in self:
            report.can_issue_with_signing_code = may_sign and report._issues_with_signing_code(person)

    def _signs_with_smartca_first(self, level):
        """True when a signature at the level goes to VNPT SmartCA without a signing code: the lab head's last level of
        the report while digital signing is on."""
        self.ensure_one()
        return (
            bool(level)
            and level.sudo().role_id.code == LAB_HEAD_ROLE
            and level == self._approval_levels()[-1:]
            and self._digital_signing_enabled()
        )

    def action_request_sign(self):
        self.ensure_one()
        if not self._signs_with_smartca_first(self._approval_check_actor()):
            return super().action_request_sign()
        self.env[MODEL_PERSON]._current()._signing_check_ready()
        try:
            return self.action_sign()
        except SigningConfirmationRequired as error:
            return self.env[MODEL_SIGNING_CONFIRMATION]._open(self, warning=error.args[0])

    def action_sign(self):
        # A signing VNPT SmartCA fails asks for a signing code first; nothing of it stands until the code is given.
        with self.env.cr.savepoint():
            return super().action_sign()

    def _approval_check_signing(self, level):
        if self._signs_with_smartca_first(level):
            self.env[MODEL_PERSON]._current()._signing_check_ready()
            return
        super()._approval_check_signing(level)

    def _digital_signing_failed(self, error):
        """A lab head's signature VNPT SmartCA could not sign issues the report with their MediLab signature once they
        confirmed it with a signing code; a signing the holder did not confirm in time is queued as before."""
        if isinstance(error, VnptSmartcaExpired) or not self._signs_with_smartca_first(self._approval_levels()[-1:]):
            return super()._digital_signing_failed(error)
        person = self.env[MODEL_PERSON]._current()
        if not person or not person._signing_window_open():
            raise SigningConfirmationRequired(
                self.env._(
                    "VNPT SmartCA could not sign %(report)s: %(error)s. Enter a code of your signing authenticator to "
                    "issue it with your MediLab signature instead.",
                    report=self.display_name,
                    error=error,
                )
            )
        return self._issue_with_signing_code(error)

    def _issue_with_signing_code(self, error):
        """Issue the report with its stamped prepared PDF and no digital signature, as with digital signing off, and
        stop its queued signing: VNPT SmartCA does not sign it later."""
        self.ensure_one()
        report = self.sudo()
        person = self.env[MODEL_PERSON]._current()
        report._issue_unsigned()
        report._digital_signing_open_items().write({"status": "cancelled", "claimed_at": False})
        report._audit(
            "integration",
            self.env._(
                "Issued with the MediLab signature of %(person)s because VNPT SmartCA could not sign the PDF: %(error)s",
                person=person.name,
                error=error,
            ),
        )
        self.env.user._bus_send(
            "simple_notification",
            {
                "type": "warning",
                "sticky": True,
                "message": self.env._(
                    "VNPT SmartCA could not sign %s, so it is issued with your MediLab signature and no digital "
                    "signature.",
                    report.display_name,
                ),
            },
        )

    def _digital_signing_open_items(self):
        self.ensure_one()
        return (
            self.env[MODEL_JOB_ITEM]
            .sudo()
            .search(
                [
                    ("job_id.key", "=", DIGITAL_SIGNING_JOB),
                    ("item_key", "=", self._digital_signing_key()),
                    ("status", "in", OPEN_ITEM_STATUSES),
                ]
            )
        )

    def _issues_with_signing_code(self, person):
        """True when the person may issue the report with a signing code: it waits for its digital signature, its
        prepared PDF still stands, no signing waits in the VNPT SmartCA app, the holder did not refuse it, and the
        person holds the lab head role of its last level."""
        self.ensure_one()
        report = self.sudo()
        if report.status != PENDING_SIGNING or not report._digital_signing_enabled():
            return False
        last = report._approval_levels()[-1:]
        if not last or last.role_id.code != LAB_HEAD_ROLE or last.role_id not in person.sudo().role_ids:
            return False
        candidate = report._candidate()
        if not candidate or not candidate._is_current():
            return False
        transaction = self.env[MODEL_SIGNING_TRANSACTION]._of(report)
        if transaction and not transaction._expired():
            return False
        return not report._digital_signing_open_items().filtered(
            lambda item: item.status == "failed" and item.last_error == REFUSAL
        )

    def action_issue_with_signing_code(self):
        """Issue the report waiting for its digital signature with the lab head's MediLab signature, asking for a code
        of their signing authenticator first when their signing window is closed."""
        self.ensure_one()
        self.check_access("read")
        person = self.env[MODEL_PERSON]._current()
        if not (person and self._has_permission("sign") and self._issues_with_signing_code(person)):
            raise UserError(self.env._("%s cannot be issued with a signing code now.", self.display_name))
        person._signing_check_ready()
        if not person._signing_window_open():
            return self.env[MODEL_SIGNING_CONFIRMATION]._open(self, issue_with_signing_code=True)
        with self.env[MODEL_DOCUMENT_LOCK]._operation(self):
            report = self.sudo()
            report._issue_with_signing_code(report._digital_signing_last_error())
        return True

    def _digital_signing_last_error(self):
        """Why VNPT SmartCA last failed to sign the report: its queued item's last error, or the last error entry of
        its audit trail."""
        self.ensure_one()
        errors = self._digital_signing_open_items().sorted("id", reverse=True).mapped("last_error")
        entry = (
            self.env[MODEL_AUDIT_ENTRY]
            .sudo()
            .search(
                [("document_model", "=", self._name), ("document_id", "=", self.id), ("action", "=", "error")],
                order="id desc",
                limit=1,
            )
        )
        return next(filter(None, errors), None) or entry.note or self.env._("VNPT SmartCA did not sign the PDF")
