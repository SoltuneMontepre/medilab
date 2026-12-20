import base64
import io
import os
import secrets
from datetime import datetime, timedelta
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from .report_case import ReportCase
from .signing_case import ACCOUNT, EXPIRES_IN, SigningCase
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    INVALID_KEY,
    INVALID_REQUEST,
    NOT_FOUND,
    PERMISSION_DENIED,
)
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED, CONFIRMATION_REQUIRED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_JOB_ITEM,
    MODEL_LABORATORY_DEVICE,
    MODEL_SIGNING_TRANSACTION,
)
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.constants.signing import DIGITAL_SIGNING_JOB
from odoo.addons.sol_laboratory.services.pdf_signing import check_pdf
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import CLIENT_ID, TOTP_SECRET
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import PASSWORD as SMARTCA_PASSWORD

CONFIRMED = {"confirmed": True}
SIGNING_JOB = "sol_laboratory.scheduled_job_digital_signing_sign"


@tagged("post_install", "-at_install")
class TestMedilabMobileTestReports(ReportCase, PhoneCalls):
    """Test reports on Medilab Mobile: the lab head lists reports waiting for signature, reads a report and its PDF,
    signs it with confirmation, or rejects it with a reason and the printed results to check again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for person in (cls.lab_head, cls.courier, cls.tester, cls.head):
            person.user_id.password = PASSWORD

    def setUp(self):
        super().setUp()

        def pre_render(printing, report_ref, res_ids=None, data=None):
            res_id = res_ids if isinstance(res_ids, int) else (res_ids or [False])[0]
            html, _type = printing._render_qweb_html(report_ref, docids=res_ids, data=data)
            return {res_id: {"stream": io.BytesIO(b"%PDF-1.7\n" + html), "attachment": None}}, "pdf"

        self.patch(type(self.env["ir.actions.report"]), "_pre_render_qweb_pdf", pre_render)

    def prepared_report(self):
        result = self.complete()
        report = self.report()
        self.prepare(report)
        return report, result

    def test_lab_head_lists_awaiting_reports_and_reads_details_and_document_screen(self):
        report, result = self.prepared_report()

        lab_head_me = self.answered(self.on_phone(self.lab_head, "GET", "/me"))
        tester_me = self.answered(self.on_phone(self.tester, "GET", "/me"))
        waiting = self.answered(self.on_phone(self.lab_head, "GET", "/test-reports?awaiting=me&limit=1"))
        detail = self.answered(self.on_phone(self.lab_head, "GET", f"/test-reports/{report.id}"))
        doc = self.answered(self.on_phone(self.lab_head, "GET", f"/documents/medilab.test.report/{report.id}"))

        self.assertTrue(lab_head_me["can"]["sign_reports"])
        self.assertFalse(tester_me["can"]["sign_reports"])
        self.assertEqual([item["id"] for item in waiting["reports"]], [report.id])
        self.assertEqual(detail["code"], report.code)
        self.assertEqual(detail["candidate_id"], report.sudo()._candidate().id)
        self.assertEqual(detail["request_id"], self.request.id)
        self.assertEqual(detail["customer"], self.customer.display_name)
        self.assertEqual([row["id"] for row in detail["results"]], [result.id])
        self.assertEqual(detail["actions"], {"sign": True, "reject": True})
        self.assertEqual(doc["screen"], "test_report")
        self.assertApiRefused(NOT_FOUND, self.on_phone(self.tester, "GET", f"/test-reports/{report.id}"))

    def test_pdf_download_serves_prepared_candidate_or_draft_print_and_checks_result_access(self):
        self.complete()
        unprepared = self.report()

        draft_pdf = self.on_phone(self.lab_head, "GET", f"/test-reports/{unprepared.id}/pdf")
        self.assertEqual(draft_pdf.status_code, 200)
        self.assertEqual(draft_pdf.headers.get("Content-Type"), "application/pdf")
        self.assertIn(b"Draft, not digitally signed", draft_pdf.content)

        candidate = self.prepare(unprepared)
        refused = self.on_phone(self.courier, "GET", f"/test-reports/{unprepared.id}/pdf")
        self.assertApiRefused(PERMISSION_DENIED, refused)

        candidate_pdf = self.on_phone(self.lab_head, "GET", f"/test-reports/{unprepared.id}/pdf")
        self.assertEqual(candidate_pdf.status_code, 200)
        self.assertEqual(candidate_pdf.content, self.prepared_pdf(unprepared))
        self.assertEqual(candidate.status, "review")

        self.sign(unprepared)
        issued_pdf = self.on_phone(self.courier, "GET", f"/test-reports/{unprepared.id}/pdf")
        self.assertEqual(issued_pdf.status_code, 200)
        self.assertEqual(issued_pdf.content, bytes(unprepared.attachment_id.raw))

    def test_signing_requires_confirmation_reviewed_candidate_and_authorization_and_issues_the_report(self):
        report, _result = self.prepared_report()
        first_candidate = report.sudo()._candidate()

        self.assertApiRefused(
            INVALID_REQUEST, self.on_phone(self.lab_head, "POST", f"/test-reports/{report.id}/sign", {})
        )
        self.assertApiRefused(
            ACTION_REFUSED, self.on_phone(self.courier, "POST", f"/test-reports/{report.id}/sign", CONFIRMED)
        )

        role_only = self.create_person(
            "Tran Role Only",
            login="role.only.report",
            permissions=("test_report.read.all",),
            roles=self.lab_head.role_ids,
        )
        role_only.user_id.password = PASSWORD
        self.assertApiRefused(
            PERMISSION_DENIED, self.on_phone(role_only, "POST", f"/test-reports/{report.id}/sign", CONFIRMED)
        )

        portal = self.portal_user()
        portal.password = PASSWORD
        self.assertApiRefused(
            PERMISSION_DENIED, self.api_sign_in(portal, "portal-phone", platform="android", name="Pixel 8")
        )

        second_candidate = self.prepare(report)
        self.assertNotEqual(first_candidate, second_candidate)
        reviewed = {"confirmed": True, "candidate_id": second_candidate.id}
        self.assertApiRefused(
            CONFIRMATION_REQUIRED, self.on_phone(self.lab_head, "POST", f"/test-reports/{report.id}/sign", reviewed)
        )
        self.answered(self.confirm_signing(self.lab_head))
        stale = self.on_phone(
            self.lab_head,
            "POST",
            f"/test-reports/{report.id}/sign",
            {"confirmed": True, "candidate_id": first_candidate.id},
        )
        self.assertApiRefused(ACTION_REFUSED, stale)

        signed = self.answered(self.on_phone(self.lab_head, "POST", f"/test-reports/{report.id}/sign", reviewed))
        self.assertEqual((signed["status"], report.status), ("issued", "issued"))
        self.assertIsNone(signed["candidate_id"])
        self.assertEqual(signed["actions"], {"sign": False, "reject": False})

        phone = self.env[MODEL_LABORATORY_DEVICE].search([("client_uid", "=", f"phone-{self.lab_head.id}")])
        phone.action_revoke()
        self.assertApiRefused(INVALID_KEY, self.on_phone(self.lab_head, "GET", f"/test-reports/{report.id}"))

    def test_rejecting_requires_a_reason_and_results_and_sends_them_back(self):
        report, result = self.prepared_report()

        no_reason = self.on_phone(
            self.lab_head, "POST", f"/test-reports/{report.id}/reject", {"reason": "   ", "result_ids": [result.id]}
        )
        no_results = self.on_phone(
            self.lab_head, "POST", f"/test-reports/{report.id}/reject", {"reason": "Recheck blank.", "result_ids": []}
        )
        self.assertApiRefused(ACTION_REFUSED, no_reason)
        self.assertApiRefused(ACTION_REFUSED, no_results)

        rejected = self.answered(
            self.on_phone(
                self.lab_head,
                "POST",
                f"/test-reports/{report.id}/reject",
                {"reason": "Recheck digestion blank.", "result_ids": [result.id]},
            )
        )
        self.assertEqual(rejected["status"], "draft")
        self.assertEqual(rejected["actions"], {"sign": False, "reject": False})
        self.assertEqual((result.status, self.test.status), ("requested", "result_entered"))


@tagged("post_install", "-at_install")
class TestMedilabMobileSmartcaSigning(SigningCase, PhoneCalls):
    """Signing a test report on Medilab Mobile while the certificate holder confirms each digital signature in the VNPT
    SmartCA app: the phone gets the signing to open in the app at once and checks it when the holder comes back, and the
    signing job finishes it when nobody checks it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lab_head.user_id.password = PASSWORD

    def sign_on_phone(self):
        """The lab head signs the lead request's report on their phone; returns the report and the answer."""
        self.complete()
        report = self.report()
        candidate = self.prepare(report)
        self.answered(self.confirm_signing(self.lab_head))
        answer = self.answered(
            self.on_phone(
                self.lab_head,
                "POST",
                f"/test-reports/{report.id}/sign",
                {"confirmed": True, "candidate_id": candidate.id},
            )
        )
        self.env.invalidate_all()
        return report, answer

    def check(self, report):
        answer = self.answered(self.on_phone(self.lab_head, "POST", f"/test-reports/{report.id}/digital-signing"))
        self.env.invalidate_all()
        return answer

    def transaction(self, report):
        return self.env[MODEL_SIGNING_TRANSACTION].search(
            [("document_model", "=", report._name), ("document_id", "=", report.id)]
        )

    def signing_item(self, report):
        return self.env[MODEL_JOB_ITEM].search(
            [("job_id.key", "=", DIGITAL_SIGNING_JOB), ("item_key", "=", report._digital_signing_key())]
        )

    def test_signing_answers_the_transaction_at_once_and_a_check_after_confirmation_issues_the_report_once(self):
        self.smartca.waiting = True

        report, signed = self.sign_on_phone()

        transaction = self.transaction(report)
        self.assertEqual((signed["status"], report.status), ("pending_signing", "pending_signing"))
        self.assertTrue(signed["digital_signing_pending"])
        self.assertNotIn("digital_signing", signed)
        self.assertEqual(
            {key: signed["smartca"][key] for key in ("tran_code", "client_id")},
            {"tran_code": transaction.tran_code, "client_id": ACCOUNT[CLIENT_ID]},
        )
        expires_at = datetime.fromisoformat(signed["smartca"]["expires_at"])
        self.assertEqual(expires_at.utcoffset(), timedelta(0))
        self.assertAlmostEqual(
            expires_at.replace(tzinfo=None),
            fields.Datetime.now() + timedelta(seconds=EXPIRES_IN),
            delta=timedelta(minutes=1),
        )
        self.assertEqual(len(self.smartca.signings()), 1)
        self.assertFalse(self.smartca.checks())
        self.assertFalse(self.digital_signature(report))

        waiting = self.check(report)
        self.assertEqual(waiting["digital_signing"]["state"], "waiting")
        self.assertIn("VNPT SmartCA", waiting["digital_signing"]["message"])
        self.assertNotIn("smartca", waiting)
        self.assertEqual(report.status, "pending_signing")

        self.smartca.waiting = False
        issued = self.check(report)
        again = self.check(report)

        self.assertEqual((issued["digital_signing"]["state"], issued["status"]), ("signed", "issued"))
        self.assertEqual((again["digital_signing"]["state"], again["status"]), ("signed", "issued"))
        self.assertEqual(report.attachment_id, self.digital_signature(report).attachment_id)
        check = check_pdf(bytes(report.attachment_id.raw))
        if check is None:
            self.fail("The issued PDF carries no digital signature.")
        self.assertTrue(check.signature_valid and check.whole_file)
        self.assertEqual(check.certificate, self.der)
        self.assertEqual(len(self.smartca.checks()), 2)
        self.assertEqual(len(self.smartca.signings()), 1)
        self.assertEqual(len(self.issued_messages(report)), 1)
        self.assertFalse(self.transaction(report))

    def test_a_check_finds_a_signing_another_check_is_finishing_still_waiting(self):
        self.smartca.waiting = True
        report, _signed = self.sign_on_phone()
        self.smartca.waiting = False
        transactions = type(self.env[MODEL_SIGNING_TRANSACTION])

        with patch.object(transactions, "try_lock_for_update", lambda records, **_kwargs: records.browse()):
            answer = self.check(report)

        self.assertEqual(answer["digital_signing"]["state"], "waiting")
        self.assertFalse(self.smartca.checks())
        self.assertFalse(self.digital_signature(report))

    def test_a_check_after_the_holder_refused_stops_the_signing_and_alerts_the_administrator(self):
        self.smartca.waiting = True
        report, _signed = self.sign_on_phone()
        self.smartca.refusing = True

        refused = self.check(report)
        again = self.check(report)

        self.assertEqual((refused["digital_signing"]["state"], refused["status"]), ("refused", "pending_signing"))
        self.assertIn("refused", refused["digital_signing"]["message"])
        self.assertEqual(again["digital_signing"]["state"], "refused")
        self.assertEqual(len(self.smartca.checks()), 1)
        item = self.signing_item(report)
        self.assertEqual(item.status, "failed")
        self.assertTrue(
            self.env["mail.activity"].search(
                [
                    ("res_model", "=", item.job_id._name),
                    ("res_id", "=", item.job_id.id),
                    ("summary", "like", item.item_key),
                ]
            )
        )
        self.assertFalse(self.transaction(report))
        self.env.ref(SIGNING_JOB)._run_batch()
        self.assertEqual(len(self.smartca.signings()), 1)

    def test_a_check_after_the_signing_expired_queues_it_and_the_job_asks_again(self):
        self.smartca.waiting = True
        report, _signed = self.sign_on_phone()
        self.smartca.expired = True

        expired = self.check(report)

        self.assertEqual((expired["digital_signing"]["state"], expired["status"]), ("expired", "pending_signing"))
        self.assertEqual(self.signing_item(report).status, "pending")
        self.assertFalse(self.transaction(report))

        self.smartca.expired = self.smartca.waiting = False
        self.env.ref(SIGNING_JOB)._run_batch()

        self.assertEqual(report.status, "issued")
        self.assertEqual(len(self.smartca.signings()), 2)
        self.assertEqual(self.check(report)["digital_signing"]["state"], "signed")

    def test_the_signing_job_finishes_a_confirmed_signing_nobody_checked(self):
        self.smartca.waiting = True
        report, _signed = self.sign_on_phone()
        job = self.env.ref(SIGNING_JOB)

        job._run_batch()
        self.assertEqual(report.status, "pending_signing")
        self.assertTrue(self.transaction(report))

        self.smartca.waiting = False
        job._run_batch()

        self.assertEqual(report.status, "issued")
        self.assertTrue(self.digital_signature(report))
        self.assertFalse(self.transaction(report))
        self.assertEqual(self.check(report)["digital_signing"]["state"], "signed")
        self.assertEqual(len(self.smartca.checks()), 2)
        self.assertEqual(len(self.issued_messages(report)), 1)

    def test_retrying_on_the_web_while_the_holder_has_not_confirmed_says_so(self):
        self.smartca.waiting = True
        report, _signed = self.sign_on_phone()

        with self.assertRaisesRegex(UserError, "not confirmed"):
            self.as_person(report, self.courier).action_retry_digital_signing()

        self.assertEqual(len(self.smartca.signings()), 1)
        self.assertTrue(self.transaction(report))

    def test_smartca_th_signs_at_once_without_a_transaction_to_open(self):
        key = base64.b32encode(secrets.token_bytes(20)).decode()
        with patch.dict(os.environ, {SMARTCA_PASSWORD: secrets.token_hex(8), TOTP_SECRET: key}):
            report, signed = self.sign_on_phone()

        self.assertEqual((signed["status"], report.status), ("issued", "issued"))
        self.assertNotIn("smartca", signed)
        self.assertFalse(self.transaction(report))
        self.assertTrue(self.digital_signature(report))

    def test_without_digital_signing_the_report_is_issued_without_a_transaction_to_open(self):
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)

        report, signed = self.sign_on_phone()

        self.assertEqual(signed["status"], "issued")
        self.assertNotIn("smartca", signed)
        self.assertFalse(self.smartca.signings())
        self.assertEqual(self.check(report)["digital_signing"]["state"], "signed")
