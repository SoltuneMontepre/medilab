from odoo.exceptions import UserError
from odoo.tests import tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_SIGNATURE

REASON = "Lead reads 0.008 mg/L against 0.002 last month; check the digestion blank."


@tagged("post_install", "-at_install")
class TestTestReportRejection(ReportCase):
    def reject(self, results, reason=REASON):
        self.as_person(self.report(), self.lab_head).action_reject(reason, results)

    def test_rejecting_without_a_reason_or_a_result_is_refused(self):
        result = self.complete()

        for reason, results in (("", result), (REASON, result.browse())):
            with self.subTest(reason=reason), self.assertRaises(UserError):
                self.reject(results, reason)

        self.assertEqual((self.report().status, result.status), ("draft", "approved"))

    def test_rejecting_withdraws_only_the_approvals_of_the_named_results_until_approved_again(self):
        arsenic = self.add_test()
        lead = self.complete()
        kept = self.complete(test=arsenic)
        report = self.report()
        signing = self.signing_tasks(report)
        candidate = self.prepare(report)
        testing = self.test._latest_testing_task()

        self.reject(lead)

        self.assertEqual(candidate.status, "obsolete")
        self.assertEqual(lead.status, "requested")
        self.assertEqual(
            (self.test.status, self.sample.status, self.request.status),
            ("result_entered", "awaiting_approval", "awaiting_approval"),
        )
        self.assertEqual(kept.status, "approved")
        # The tester's signature stands, so the result is neither entered nor sent again.
        signatures = self.env[MODEL_SIGNATURE].search(
            [("document_model", "=", lead._name), ("document_id", "=", lead.id), ("withdrawn_at", "=", False)]
        )
        self.assertEqual(signatures.signer_id, self.tester)
        self.assertEqual((self.test._latest_testing_task(), testing.status), (testing, "done"))
        head = self.as_person(lead, self.head)
        self.assertTrue(head.approval_can_sign and head.approval_can_reject)
        self.assertFalse(self.as_person(lead, self.tester).approval_can_sign)
        self.assertEqual(report.status, "draft")
        self.assertEqual(self.signing_tasks(report), signing)
        self.assertNotIn(report, self.waiting_for("to_sign"))
        self.assertFalse(self.as_person(report, self.lab_head).approval_can_sign)
        # No PDF is prepared while the results wait for approval.
        self.run_preparation()
        self.assertFalse(report._candidate())

        self.approve(lead)

        self.assertEqual(self.request.status, "completed")
        self.assertIn(report, self.waiting_for("to_sign"))
        # The lab head reviews the new PDF in the same signing task.
        self.assertEqual(self.signing_tasks(report), signing)
        self.assertEqual(signing.action, "sign")
        self.run_preparation()
        replacement = report._candidate()
        self.assertNotEqual(replacement, candidate)
        self.assertEqual(replacement.report_number, candidate.report_number)
        self.sign(report)
        self.assertEqual((report.status, replacement.status), ("issued", "issued"))

    def test_the_head_is_told_why_a_named_result_waits_for_approval_again(self):
        self.department.manager_id = self.head.employee_id
        self.head.user_id.notification_type = "inbox"
        lead = self.complete()

        self.reject(lead)

        notice = self.env["mail.message"].search(
            [("model", "=", lead._name), ("res_id", "=", lead.id), ("body", "ilike", "digestion blank")]
        )
        self.assertEqual(notice.notification_ids.res_partner_id, self.head.user_id.partner_id)

    def test_the_head_rejects_a_named_result_to_its_tester(self):
        lead = self.complete()
        self.reject(lead)

        self.as_person(lead, self.head).action_reject("The digestion blank was contaminated.")

        retest = self.test._testing_task()
        self.assertEqual((lead.status, self.test.status), ("rejected", "testing"))
        self.assertEqual((retest.status, retest.assignee_id), ("assigned", self.tester))

    def test_a_named_result_the_head_entered_is_approved_again_by_the_head(self):
        self.take_task(self.head)
        lead = self.enter(self.head)
        self.send(lead, self.head)
        self.approve(lead)

        self.reject(lead)

        self.assertEqual(lead.status, "requested")
        self.approve(lead)
        self.assertEqual((lead.status, self.request.status), ("approved", "completed"))
