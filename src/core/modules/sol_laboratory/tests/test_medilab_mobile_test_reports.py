import io

from odoo.tests import tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    INVALID_KEY,
    INVALID_REQUEST,
    NOT_FOUND,
    PERMISSION_DENIED,
)
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED, CONFIRMATION_REQUIRED
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_DEVICE

CONFIRMED = {"confirmed": True}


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

        self.assertApiRefused(INVALID_REQUEST, self.on_phone(self.lab_head, "POST", f"/test-reports/{report.id}/sign", {}))
        self.assertApiRefused(ACTION_REFUSED, self.on_phone(self.courier, "POST", f"/test-reports/{report.id}/sign", CONFIRMED))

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
        self.assertEqual((result.status, self.test.status), ("none", "testing"))
