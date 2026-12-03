from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST, NOT_FOUND, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED, CONFIRMATION_REQUIRED
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_RESULT

CONFIRMED = {"confirmed": True}


@tagged("post_install", "-at_install")
class TestMedilabMobileChangeRequests(ChangeRequestCase, PhoneCalls):
    """Change requests on Medilab Mobile: the lab head lists requests waiting for approval, approves result and report
    change requests, or rejects them with a reason."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for person in (cls.lab_head, cls.courier, cls.tester, cls.head):
            person.user_id.password = PASSWORD

    def test_lab_head_lists_and_reads_change_requests_and_document_screen(self):
        result = self.complete()
        change = self.raise_on(result)

        lab_head_me = self.answered(self.on_phone(self.lab_head, "GET", "/me"))
        tester_me = self.answered(self.on_phone(self.tester, "GET", "/me"))
        waiting = self.answered(self.on_phone(self.lab_head, "GET", "/change-requests?awaiting=me"))
        lab_head_counts = self.answered(self.on_phone(self.lab_head, "GET", "/waiting"))
        tester_counts = self.answered(self.on_phone(self.tester, "GET", "/waiting"))
        detail = self.answered(self.on_phone(self.lab_head, "GET", f"/change-requests/{change.id}"))
        doc = self.answered(self.on_phone(self.lab_head, "GET", f"/documents/medilab.change.request/{change.id}"))

        self.assertTrue(lab_head_me["can"]["sign_change_requests"])
        self.assertFalse(tester_me["can"]["sign_change_requests"])
        self.assertEqual([item["id"] for item in waiting["change_requests"]], [change.id])
        self.assertEqual(lab_head_counts["change_requests"], len(waiting["change_requests"]))
        self.assertEqual(tester_counts["change_requests"], 0)
        self.assertEqual(detail["code"], change.code)
        self.assertEqual(
            detail["document"],
            {
                "model": MODEL_TEST_RESULT,
                "id": result.id,
                "code": self.sample.code,
                "screen": "test_result",
            },
        )
        self.assertEqual(detail["actions"], {"sign": True, "reject": True})
        self.assertEqual(doc["screen"], "change_request")
        self.assertApiRefused(NOT_FOUND, self.on_phone(self.courier, "GET", f"/change-requests/{change.id}"))

    def test_approving_result_and_report_change_requests_creates_new_versions(self):
        result = self.complete()
        result_change = self.raise_on(result)

        self.assertApiRefused(
            INVALID_REQUEST, self.on_phone(self.lab_head, "POST", f"/change-requests/{result_change.id}/sign", {})
        )
        self.assertApiRefused(
            CONFIRMATION_REQUIRED,
            self.on_phone(self.lab_head, "POST", f"/change-requests/{result_change.id}/sign", CONFIRMED),
        )
        self.answered(self.confirm_signing(self.lab_head))
        approved = self.answered(
            self.on_phone(self.lab_head, "POST", f"/change-requests/{result_change.id}/sign", CONFIRMED)
        )
        self.assertEqual(approved["status"], "applied")
        self.assertIsNotNone(approved["new_document"])
        self.assertEqual(approved["new_document"]["screen"], "test_result")

        new_result = self.env[MODEL_TEST_RESULT].browse(approved["new_document"]["id"])
        self.send(new_result)
        self.approve(new_result)
        report = self.report()
        self.sign(report)

        report_change = self.raise_on(
            report,
            person=self.courier,
            change="Reissue with updated address.",
            reason="Customer registered a new head office.",
        )
        approved_report = self.answered(
            self.on_phone(self.lab_head, "POST", f"/change-requests/{report_change.id}/sign", CONFIRMED)
        )
        self.assertEqual(approved_report["status"], "applied")
        self.assertEqual(approved_report["new_document"]["model"], MODEL_TEST_REPORT)
        self.assertEqual(approved_report["new_document"]["screen"], "test_report")

    def test_rejecting_requires_a_reason_and_checks_permissions(self):
        result = self.complete()
        change = self.raise_on(result)

        self.assertApiRefused(
            ACTION_REFUSED, self.on_phone(self.tester, "POST", f"/change-requests/{change.id}/reject", {"reason": "No"})
        )
        role_only = self.create_person(
            "Pham Role Only",
            login="role.only.change",
            permissions=("change_request.read.all",),
            roles=self.lab_head.role_ids,
        )
        role_only.user_id.password = PASSWORD
        self.assertApiRefused(
            PERMISSION_DENIED,
            self.on_phone(role_only, "POST", f"/change-requests/{change.id}/reject", {"reason": "Not allowed."}),
        )
        self.assertApiRefused(
            ACTION_REFUSED,
            self.on_phone(self.lab_head, "POST", f"/change-requests/{change.id}/reject", {"reason": "   "}),
        )

        rejected = self.answered(
            self.on_phone(
                self.lab_head,
                "POST",
                f"/change-requests/{change.id}/reject",
                {"reason": "The original log matches 0.008."},
            )
        )
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["rejection_reason"], "The original log matches 0.008.")
        self.assertEqual(rejected["actions"], {"sign": False, "reject": False})
