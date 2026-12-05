from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from .json_rpc_case import JsonRpcCase
from .signing_case import SigningCase
from .signing_ready import signing_code
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_LEVEL,
    MODEL_ROLE,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.report_templates import CANDIDATE_REVIEW, REVIEWED_CANDIDATE_CONTEXT

USER_ERROR = "odoo.exceptions.UserError"
ACCESS_ERROR = "odoo.exceptions.AccessError"
REASON = "Lead reads 0.008 mg/L against 0.002 last month; check the digestion blank."
ROLE_REFUSAL = "Only people with the role Lab head, or the role of a later level, can act at this level."
OUTAGE_REFUSAL = "Viettel Sign could not sign the PDF. It is retried automatically."


@tagged("post_install", "-at_install")
class TestApiWf06(JsonRpcCase, SigningCase, ChangeRequestCase):
    """WF-06 API cases: the lab head signs or rejects the report of the lead request, whose PDF Viettel Sign signs,
    and sample delivery staff record its delivery, each called over HTTP as the back office calls them."""

    def press_sign(self, report, candidate):
        """The lab head presses Sign on the prepared PDF they reviewed, then confirms with a code of their signing
        authenticator, as the form does."""
        self.sign_in(self.lab_head.user_id)
        context = {REVIEWED_CANDIDATE_CONTEXT: candidate.id}
        step = self.call(MODEL_TEST_REPORT, "action_request_sign", [report.ids], {"context": context})
        self.call(MODEL_SIGNING_CONFIRMATION, "write", [[step["res_id"]], {"code": signing_code()}])
        self.call(MODEL_SIGNING_CONFIRMATION, "action_confirm", [[step["res_id"]]], {"context": context})

    def pending_report(self):
        """The report the lab head signed while Viettel Sign was unreachable."""
        self.viettel.down = True
        report = self.issue()
        self.assertEqual(report.status, "pending_signing")
        return report

    def test_a_signature_below_the_last_level_puts_the_report_in_signing(self):
        chain = self.env[MODEL_TEST_REPORT]._approval_chain()
        self.env[MODEL_APPROVAL_LEVEL].create(
            {
                "chain_id": chain.id,
                "sequence": max(chain.level_ids.mapped("sequence")) + 10,
                "name": "Director",
                "role_id": self.env[MODEL_ROLE].create({"code": "qa_director", "name": "Director"}).id,
                "same_department": False,
                "can_reject": True,
            }
        )
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        self.press_sign(report, candidate)

        self.assertEqual(report.status, "signing")
        self.assertEqual(self.standing_signatures(report).signer_id, self.lab_head)
        self.assertFalse(report.attachment_id)
        self.assertEqual(self.request.status, "completed")

    def test_the_last_signature_leaves_the_report_pending_digital_signing_while_viettel_sign_is_unreachable(self):
        self.viettel.down = True
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        self.press_sign(report, candidate)

        self.assertEqual(report.status, "pending_signing")
        self.assertEqual(self.standing_signatures(report).signer_id, self.lab_head)
        self.assertFalse(report.attachment_id)
        self.assertEqual(self.request.status, "completed")

    def test_the_last_signature_issues_the_report_and_reports_its_test_request(self):
        self.complete()
        report = self.report()
        candidate = self.prepare(report)
        self.assertEqual(self.request.status, "completed")

        self.press_sign(report, candidate)

        self.assertEqual((report.status, report.code), ("issued", candidate.report_number))
        self.assertEqual((self.request.status, self.sample.status), ("reported", "reported"))

    def test_retrying_the_digital_signing_issues_a_pending_report_once_viettel_sign_answers(self):
        report = self.pending_report()
        self.viettel.down = False
        self.sign_in(self.lab_head.user_id)

        self.call(MODEL_TEST_REPORT, "action_retry_digital_signing", [report.ids])

        self.assertEqual(report.status, "issued")
        self.assertEqual(report.attachment_id, self.digital_signature(report).attachment_id)
        self.assertTrue(report.attachment_id)

    def test_retrying_the_digital_signing_is_refused_while_viettel_sign_is_unreachable(self):
        report = self.pending_report()
        self.sign_in(self.lab_head.user_id)

        refused = self.refusal(MODEL_TEST_REPORT, "action_retry_digital_signing", [report.ids])

        self.assertEqual(refused, (USER_ERROR, OUTAGE_REFUSAL))
        self.assertEqual(report.status, "pending_signing")
        self.assertFalse(report.attachment_id)

    def test_issuing_the_replacement_marks_the_issued_report_replaced(self):
        report = self.issue()
        change = self.raise_on(
            report,
            person=self.courier,
            change="Reissue the report with the customer's new registered name.",
            reason="The customer changed its business registration.",
        )
        self.sign(change)
        version = self.env[MODEL_TEST_REPORT].browse(change.new_document_id)
        candidate = self.prepare(version)
        self.assertEqual((report.status, version.status), ("issued", "draft"))

        self.press_sign(version, candidate)

        self.assertEqual((report.status, version.status), ("replaced", "issued"))

    def test_the_lab_head_cannot_sign_a_report_before_its_pdf_is_prepared(self):
        self.complete()
        report = self.report()
        self.sign_in(self.lab_head.user_id)

        refused = self.refusal(MODEL_TEST_REPORT, "action_request_sign", [report.ids])

        self.assertEqual(refused, (USER_ERROR, "Prepare the report's PDF and review it before signing."))
        self.assertEqual(report.status, "draft")
        self.assertFalse(self.standing_signatures(report))

    def test_sample_delivery_staff_cannot_sign_a_report(self):
        self.complete()
        report = self.report()
        candidate = self.prepare(report)
        self.sign_in(self.courier.user_id)

        refused = self.refusal(
            MODEL_TEST_REPORT,
            "action_request_sign",
            [report.ids],
            {"context": {REVIEWED_CANDIDATE_CONTEXT: candidate.id}},
        )

        self.assertEqual(refused, (USER_ERROR, ROLE_REFUSAL))
        self.assertEqual(report.status, "draft")
        self.assertFalse(self.standing_signatures(report))

    def test_rejecting_a_report_without_a_reason_or_a_named_result_is_refused(self):
        lead = self.complete()
        report = self.report()
        candidate = self.prepare(report)
        self.sign_in(self.lab_head.user_id)

        no_result = self.refusal(MODEL_TEST_REPORT, "action_reject", [report.ids, REASON, []])
        no_reason = self.refusal(MODEL_TEST_REPORT, "action_reject", [report.ids, "   ", lead.ids])

        self.assertEqual(no_result, (USER_ERROR, "Name the results to check again."))
        self.assertEqual(no_reason, (USER_ERROR, "A rejection needs a reason."))
        self.assertEqual((report.status, candidate.status, lead.status), ("draft", CANDIDATE_REVIEW, "approved"))

    def test_sample_delivery_staff_cannot_record_the_delivery_of_a_draft_report(self):
        self.complete()
        report = self.report()
        self.prepare(report)
        self.sign_in(self.courier.user_id)

        refused = self.refusal(MODEL_TEST_REPORT, "action_record_delivery", [report.ids])

        self.assertEqual(
            refused, (USER_ERROR, f"Only an issued report not delivered yet can be delivered: {report.code}")
        )
        self.assertEqual(report.status, "draft")
        self.assertFalse(report.delivered_at)

    def test_an_email_delivery_to_a_recipient_without_an_address_is_refused(self):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan"})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        report = self.issue()
        self.sign_in(self.courier.user_id)

        refused = self.refusal(MODEL_TEST_REPORT, "action_record_delivery", [report.ids])

        self.assertEqual(refused, (USER_ERROR, "Mai Thi Lan has no email address to send the report to."))
        self.assertFalse(report.delivered_at)
        self.assertNotIn(report, self.waiting_for("to_deliver"))

    def test_the_lab_head_cannot_record_the_delivery_of_an_issued_report(self):
        report = self.issue()
        self.sign_in(self.lab_head.user_id)

        name, _message = self.refusal(MODEL_TEST_REPORT, "action_record_delivery", [report.ids])

        self.assertEqual(name, ACCESS_ERROR)
        self.assertEqual(report.status, "issued")
        self.assertFalse(report.delivered_at)
