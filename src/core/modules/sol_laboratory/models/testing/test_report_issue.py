from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.approvals import (
    DECISION_REJECTED,
    STATE_APPLIED,
    STATE_APPROVED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_DIGITAL_SIGNATURE,
    MODEL_IR_ATTACHMENT,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.report_templates import CANDIDATE_ISSUED, REVIEWED_CANDIDATE_CONTEXT
from odoo.addons.sol_laboratory.constants.tasks import REPORT_DRAFTED_TRIGGER, SIGNING_ACTION
from odoo.addons.sol_laboratory.models.testing.test_report import CURRENT_STATUSES, ISSUED_STATUSES, file_stem

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportBase
else:
    TestReportBase = object

# The status of a report whose last level signed while its digitally signed PDF is not stored yet.
PENDING_SIGNING = "pending_signing"
# The statuses of a report not issued yet.
UNISSUED_STATUSES = ("draft", "signing", PENDING_SIGNING)
# The most characters of the description the VNPT SmartCA app shows for a report's signing.
SIGNING_DESCRIPTION_LENGTH = 100


# Phiếu Kết Quả: the lab head signs its prepared PDF, which is stored, digitally signed when signing is on, before the
# report is issued; result corrections stop its signing or replace it.
class TestReport(models.Model, TestReportBase):
    _inherit = MODEL_TEST_REPORT

    @api.depends("document_version", "status")
    def _compute_digital_signature(self):
        result = super()._compute_digital_signature()
        for report in self:
            # Only an approved report waits for its signed PDF, also once its queued signing gave up; a signing queued
            # before an approval was withdrawn no longer waits.
            report.digital_signing_pending = report.status == PENDING_SIGNING
        return result

    def _approval_check_actor(self, rejecting=False):
        level = super()._approval_check_actor(rejecting)
        if not rejecting:
            if self._corrections_open():
                raise UserError(
                    self.env._(
                        "A result the report prints is being corrected; the report is signed once it is decided."
                    )
                )
            self._check_signable_candidate()
        return level

    def _check_signable_candidate(self):
        """The prepared PDF the signer signs: the one they reviewed, with its signature box and still matching the
        report's sources."""
        candidate = self._candidate()
        if not candidate:
            raise UserError(self.env._("Prepare the report's PDF and review it before signing."))
        reviewed = self.env.context.get(REVIEWED_CANDIDATE_CONTEXT)
        if reviewed and reviewed != candidate.id:
            raise UserError(
                self.env._("A new PDF of the report was prepared since you opened it; review it before signing.")
            )
        if not candidate.sudo().signature_box:
            raise UserError(
                self.env._(
                    "The prepared PDF has no box for the report's signatures; prepare the PDF again before signing."
                )
            )
        if not candidate._is_current():
            raise UserError(
                self.env._(
                    "The prepared PDF no longer matches its template, its draft or the business records; reopen the "
                    "draft and prepare the PDF again."
                )
            )
        return candidate

    def _approval_document_hash(self):
        # A signature of the report binds the prepared PDF its signer reviewed.
        return self._candidate().sha256 or False

    def _approval_set_state(self, state):
        if state == STATE_APPROVED:
            # The signing task stays open until the report is issued, so a report left pending digital signing waits in
            # the to-do list of the lab head who signed it for their signing code or a retry.
            self.env[MODEL_TASK]._hand_to_actor(self, SIGNING_ACTION)
            self._release()
            return
        # A withdrawn signature makes the stamped PDF obsolete; signing again stamps it again.
        self._candidate()._clear_stamp()
        if state == STATE_REQUESTED:
            self.status = "signing"
        else:
            # A rejection keeps the signing task: the lab head reviews the new PDF in it once the results are approved
            # again.
            self.status = "draft"

    def _release(self):
        """Stamp the report's signatures on its prepared PDF, then store it and issue the report: digitally signed
        first when digital signing is on, otherwise as it is. While VNPT SmartCA fails the report waits pending digital
        signing, its approvals standing."""
        self.ensure_one()
        report = self.sudo()
        report._candidate()._stamp(report._report_signers())
        report.status = PENDING_SIGNING
        if report._digital_signing_enabled():
            report._digital_signing_start()
        else:
            report._issue_unsigned()

    def _report_signers(self):
        """The report's own signatures that stand, in level order, as its box prints them."""
        return self.sudo()._print_signers(result_approvers=False)

    def _issue_unsigned(self):
        report = self.sudo()
        report._issue(report._attach_pdf(report._issuable_candidate()._signed_pdf()))

    def _issuable_candidate(self):
        """The prepared PDF to issue: the report's last level signed, every signature still stands and the PDF still
        matches its sources. A retry checks it again, so a withdrawn approval or a correction stops it."""
        self.ensure_one()
        report = self.sudo()
        candidate = report._candidate()
        if report.status != PENDING_SIGNING or not report._approval_chain_fully_signed():
            raise UserError(self.env._("%s is not approved, so its PDF cannot be issued.", report.display_name))
        if not candidate or not candidate._is_current():
            raise UserError(
                self.env._(
                    "The prepared PDF of %s no longer matches its sources, so it cannot be issued.", report.display_name
                )
            )
        return candidate

    def _attach_pdf(self, pdf):
        return (
            self.env[MODEL_IR_ATTACHMENT]
            .sudo()
            .create(
                {
                    "name": self._digital_signing_filename(),
                    "raw": pdf,
                    "mimetype": "application/pdf",
                    "res_model": self._name,
                    "res_id": self.id,
                }
            )
        )

    def _issue(self, attachment):
        """Issue the report with its stored PDF: mark its prepared PDF issued, its signing task done, the report it
        replaces replaced and its request and samples reported, retain the kept samples and tell the customer, once."""
        self.ensure_one()
        report = self.sudo()
        if report.status in ISSUED_STATUSES:
            return
        candidate = report._candidate()
        report.write({"issued_at": fields.Datetime.now(), "status": "issued", "attachment_id": attachment.id})
        self.env[MODEL_TASK]._close_for_document(report, SIGNING_ACTION)
        candidate.status = CANDIDATE_ISSUED
        report.replaces_id.status = "replaced"
        request = report.request_id
        reported = request.sample_ids.filtered(lambda sample: sample.status == "completed")
        reported.status = "reported"
        reported._retain(report._report_day())
        if request.status != "reported":
            request._set_status("reported")
        report._notify_issued()

    def _digital_signing_fully_signed(self):
        return self.status in (PENDING_SIGNING, *ISSUED_STATUSES)

    def _digital_signing_filename(self):
        return f"{file_stem(self.code)}.pdf"

    def _digital_signing_description(self):
        # The certificate holder sees the report number and its customer, whose name is cut to keep the text short.
        report = self.sudo()
        customer = report.customer_id.name
        if not customer:
            return report.display_name
        prefix = f"{report.display_name} – "
        room = SIGNING_DESCRIPTION_LENGTH - len(prefix)
        if len(customer) > room:
            customer = customer[: room - 1].rstrip() + "…"
        return prefix + customer

    def _digital_signing_source(self):
        # VNPT SmartCA signs the PDF the lab head reviewed with their signatures stamped, never a new rendering.
        return self._issuable_candidate()._signed_pdf()

    def _digital_sign(self):
        # A report still pending once digital signing is turned off is issued with its prepared PDF as it is.
        if self.status == PENDING_SIGNING and not self._digital_signing_enabled():
            self._issue_unsigned()
            return self.env[MODEL_DIGITAL_SIGNATURE]
        return super()._digital_sign()

    def _digital_signing_done(self, signature):
        self._issue(signature.attachment_id)

    def _digital_signed_pdf(self):
        # An issued report prints its stored PDF, also one issued while digital signing was off.
        if self.sudo().status in ISSUED_STATUSES:
            return bytes(self.sudo().attachment_id.raw)
        return super()._digital_signed_pdf()

    def _change_request_ready(self, change_request):
        """True once the report's change request can create the replacement: no result correction linked to it waits
        for its chain, and every result the report prints is approved."""
        report = self.sudo()
        return not change_request.sudo().result_change_request_ids.filtered(
            lambda correction: correction.status == STATE_REQUESTED
        ) and all(result.status == STATE_APPROVED for result in report.result_ids)

    def _corrections_open(self):
        """True while a change request on a result the report prints is not decided yet."""
        report = self.sudo()
        return bool(
            self.env[MODEL_CHANGE_REQUEST]
            .sudo()
            .search_count(
                [
                    ("document_model", "=", MODEL_TEST_RESULT),
                    ("document_id", "in", report.result_ids.ids),
                    ("status", "=", STATE_REQUESTED),
                ],
                limit=1,
            )
        )

    @api.model
    def _correction_request(self, result, requested_change, reason, person):
        """The change request of the current report that prints the result, which a correction of the result joins:
        the report's open one, the one whose replacement is still unissued, or a new one; none when no current report
        prints the result."""
        report = self.sudo().search(
            [("request_id", "=", result.sudo().sample_id.request_id.id), ("status", "in", CURRENT_STATUSES)]
        )
        if result not in report.result_ids:
            return self.env[MODEL_CHANGE_REQUEST]
        requests = self.env[MODEL_CHANGE_REQUEST].sudo()
        replacement = self.sudo().search([("replaces_id", "=", report.id)])
        if replacement:
            return requests.search(
                [
                    ("document_model", "=", self._name),
                    ("status", "=", STATE_APPLIED),
                    ("new_document_id", "=", replacement.id),
                ],
                limit=1,
            )
        return requests.search(
            [
                ("document_model", "=", self._name),
                ("document_id", "=", report.id),
                ("status", "in", (STATE_REQUESTED, STATE_APPROVED)),
            ],
            limit=1,
        ) or requests.create(
            {
                "document_model": self._name,
                "document_id": report.id,
                "requested_by_id": person.id,
                "requested_change": self.env._(
                    "Replace the report with the corrected result %(result)s: %(change)s",
                    result=result.sudo().display_name,
                    change=requested_change,
                ),
                "reason": reason,
            }
        )

    @api.model
    def _stop_signing(self, requests, reason):
        """A correction of a result stops the signing of its request's unissued report: its signatures are withdrawn,
        its prepared PDF becomes obsolete and its signing task is cancelled until the corrected results are approved."""
        for report in self.sudo().search([("request_id", "in", requests.ids), ("status", "in", UNISSUED_STATUSES)]):
            if report._approval_open_rows():
                report._approval_restart()
            report._candidate()._invalidate(reason)
            self.env[MODEL_TASK]._cancel_for_document(report, SIGNING_ACTION)

    @api.model
    def _restart_stale_signing(self):
        """An unissued report whose signed PDF no longer matches its sources, such as after the printed text of a result
        changed, cannot be issued: its signatures are withdrawn and its PDF becomes obsolete, so a new PDF is prepared
        and the lab head signs it in a fresh signing task."""
        reason = self.env._("The signed PDF no longer matches the report's sources; it is prepared and signed again.")
        tasks = self.env[MODEL_TASK]
        for report in self.sudo().search([("status", "in", ("signing", PENDING_SIGNING))]):
            candidate = report._candidate()
            if candidate and candidate._is_current():
                continue
            report._approval_restart()
            candidate._invalidate(reason)
            tasks._cancel_for_document(report, SIGNING_ACTION)
            if not report._corrections_open():
                report._open_signing_task(reason)

    @api.model
    def _open_pending_signing_tasks(self):
        """Give each report pending digital signing that has no open signing task one, so it waits in the lab head's
        to-do list until it is issued."""
        tasks = self.env[MODEL_TASK]
        for report in self.sudo().search([("status", "=", PENDING_SIGNING)]):
            if not tasks._system_tasks_of(report, SIGNING_ACTION):
                tasks._create_for_event(REPORT_DRAFTED_TRIGGER, document=report)

    @api.model
    def _follow_corrections(self, requests):
        """Once results of the requests are approved, or a correction of one is rejected: create the replacements whose
        change requests waited for them, and give an unsigned report whose results are all approved and none is being
        corrected a fresh signing task."""
        reports = self.sudo().search([("request_id", "in", requests.ids)])
        current = reports.filtered(lambda report: report._change_request_open())
        waiting = (
            self.env[MODEL_CHANGE_REQUEST]
            .sudo()
            .search(
                [
                    ("document_model", "=", self._name),
                    ("document_id", "in", current.ids),
                    ("status", "=", STATE_APPROVED),
                ]
            )
        )
        for change_request in waiting:
            change_request._apply()
        for report in reports.filtered(lambda report: report.status in ("draft", "signing")):
            if not report._results_approved() or report._corrections_open():
                continue
            # The lab head's rejection stays on record; the replacement is signed again from the first level.
            if any(row.decision == DECISION_REJECTED for row in report._approval_open_rows()):
                report._approval_restart()
            report._open_signing_task()
