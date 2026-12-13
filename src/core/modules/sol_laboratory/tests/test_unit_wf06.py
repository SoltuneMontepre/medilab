from unittest.mock import patch

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged
from odoo.tools import html2plaintext

from .audit_case import AuditLookup
from .change_request_case import ChangeRequestCase
from .signing_case import SigningCase, self_signed
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_JOB_ITEM,
    MODEL_SIGNATURE,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_REJECT,
)
from odoo.addons.sol_laboratory.constants.report_templates import REVIEWED_CANDIDATE_CONTEXT
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.services.pdf_signing import check_pdf
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

REASON = "Lead reads 0.008 mg/L against 0.002 last month; check the digestion blank."
SIGNING_JOB = "sol_laboratory.scheduled_job_digital_signing_sign"
DELIVERED_EVENT = "sol_laboratory.event_test_report_delivered"
ROLE_REFUSAL = "Only people with the role Lab head, or the role of a later level, can act at this level."
UNAPPROVED_REFUSAL = "A report is signed once every result of its test request is approved."
OUTAGE_WARNING = "%s is approved, but Viettel Sign could not sign its PDF. It is retried automatically."


@tagged("post_install", "-at_install")
class TestUnitWf06(HttpCase, SigningCase, ChangeRequestCase, AuditLookup):
    """The lab head signs or rejects the report of the lead request, whose PDF Viettel Sign signs while digital signing
    is on; sample delivery staff record its delivery, and the customer's portal user downloads it. The head of the
    department can open reports but holds no role of their chain."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer.email = "qa@anphu.example"
        cls.portal = cls.portal_user()
        cls.grant(cls.head, "test_report.read.all", "test_report_candidate.read.all")

    def sign_reviewed(self, report, candidate, person=None):
        """Sign the report as the person, the lab head by default, from the prepared PDF they opened."""
        self.as_person(report, person or self.lab_head).with_context(
            **{REVIEWED_CANDIDATE_CONTEXT: candidate.id}
        ).action_sign()

    def sign_capturing_warnings(self, report, candidate):
        """Sign the report as the lab head and return the warnings shown, as (user, message)."""
        with patch.object(type(self.env["res.users"]), "_bus_send", autospec=True) as sent:
            self.sign_reviewed(report, candidate)
        return [
            (call.args[0], call.args[2]["message"])
            for call in sent.call_args_list
            if call.args[1] == "simple_notification" and call.args[2].get("type") == "warning"
        ]

    def reject(self, report, results, reason=REASON, person=None):
        self.as_person(report, person or self.lab_head).action_reject(reason, results)

    def deliver(self, report, person=None):
        self.deliver_report(report, person)

    def download(self, report):
        return self.url_open(f"/my/test-reports/{report.id}/download")

    def portal_listing(self):
        self.authenticate("hoa.portal", "hoa.portal")
        return self.url_open("/my/test-reports").text

    def signing_items(self, report):
        return self.env[MODEL_JOB_ITEM].search(
            [
                ("job_id", "=", self.env.ref(SIGNING_JOB).id),
                ("document_model", "=", report._name),
                ("document_id", "=", report.id),
            ]
        )

    def delivery_messages(self, report):
        return self.env["mail.message"].search(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref(DELIVERED_EVENT).id),
            ]
        )

    def report_state(self, report):
        """What signing, rejecting or delivering the report changes."""
        report.invalidate_recordset()
        return (
            report.status,
            report.code,
            report.attachment_id,
            report.delivered_at,
            report.delivered_by_id,
            self.standing_signatures(report).ids,
            report.candidate_ids.mapped("status"),
            self.entries(report).ids,
        )

    def result_state(self, result):
        result.invalidate_recordset()
        signatures = self.env[MODEL_SIGNATURE].search(
            [("document_model", "=", result._name), ("document_id", "=", result.id), ("withdrawn_at", "=", False)]
        )
        return result.status, signatures.ids, result.sample_test_id._testing_task().ids

    def recipient(self, **values):
        recipient = self.env["res.partner"].create({"name": "Mai Thi Lan", **values})
        self.request.write({"delivery_method": "email", "report_recipient_id": recipient.id})
        return recipient

    def assert_signed_and_approved(self, report):
        """The audit entries of the lab head's signature at their level and of the approval of the chain."""
        sign = self.entries(report, "sign")
        approve = self.entries(report, "approve")
        self.assertEqual((sign.note, sign.user_id), ("Lab head", self.lab_head.user_id))
        self.assertEqual((approve.note, approve.user_id), (report._approval_chain().name, self.lab_head.user_id))

    def assert_released_once(self, report):
        message = self.issued_messages(report)
        self.assertEqual(len(message), 1)
        self.assertEqual(message.subtype_id.name, "Results released")
        self.assertEqual(message.notification_ids.res_partner_id, self.customer.partner_id)

    def assert_issued_from(self, report, candidate):
        self.assertEqual(report.status, "issued")
        self.assertEqual(report.code, candidate.report_number)
        self.assertEqual(candidate.status, "issued")
        self.assertEqual(self.request.status, "reported")

    def assert_pending_digital_signing(self, report, warnings):
        self.assertEqual(report.status, "pending_signing")
        self.assertFalse(report.attachment_id)
        self.assertEqual(self.standing_signatures(report).signer_id, self.lab_head)
        self.assertEqual(warnings, [(self.lab_head.user_id, OUTAGE_WARNING % report.code)])
        self.assertEqual(self.signing_items(report).status, "pending")
        self.assert_signed_and_approved(report)
        self.assertFalse(self.issued_messages(report))
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        with self.assertRaises(UserError):
            self.deliver(report)
        self.assertFalse(report.delivered_at)
        self.assertNotIn(report.code, self.portal_listing())
        self.assertEqual(self.download(report).status_code, 404)

    def assert_sent_back(self, report, candidate, signing, results):
        """The report waits in draft out of Reports to Sign, its PDF obsolete and its signing task open, while each
        named result waits unsigned in its department's queue."""
        self.assertEqual(report.status, "draft")
        self.assertNotIn(report, self.waiting_for("to_sign"))
        self.assertEqual(
            (candidate.status, candidate.invalidated_reason), ("obsolete", "The lab head rejected the report.")
        )
        self.assertEqual((self.signing_tasks(report), signing.status), (signing, "open"))
        for result in results:
            status, signatures, _tasks = self.result_state(result)
            self.assertEqual((status, signatures), ("none", []))
            testing = result.sample_test_id._testing_task()
            self.assertEqual((testing.status, testing.department_id), ("open", self.department))
            self.assertFalse(testing.assignee_id)
            self.assertEqual(testing.note, f"Report of {self.request.code} rejected: {REASON}")
        rejection = self.entries(report, "reject")
        self.assertEqual(
            (rejection.note, rejection.user_id),
            (f"Lab head, version {report.document_version}: {REASON}", self.lab_head.user_id),
        )

    def test_signing_with_digital_signing_off_issues_the_reviewed_pdf_under_its_reserved_number(self):
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        self.sign_reviewed(report, candidate)

        self.assert_issued_from(report, candidate)
        self.assertEqual(bytes(report.attachment_id.raw), candidate._signed_pdf())
        self.assertIsNone(check_pdf(bytes(report.attachment_id.raw)))
        self.assert_released_once(report)
        self.assert_signed_and_approved(report)

    def test_signing_with_digital_signing_on_issues_the_pdf_viettel_sign_signed(self):
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        self.sign_reviewed(report, candidate)

        self.assert_issued_from(report, candidate)
        signature = self.digital_signature(report)
        self.assertEqual(report.digital_signature_id, signature)
        self.assertEqual(report.attachment_id, signature.attachment_id)
        check = check_pdf(bytes(report.attachment_id.raw))
        if check is None:
            self.fail("The stored PDF carries no digital signature.")
        self.assertTrue(check.signature_valid and check.whole_file)
        self.assertEqual(check.certificate, self.der)
        self.assert_released_once(report)
        self.assert_signed_and_approved(report)

    def test_signing_while_viettel_sign_is_unreachable_leaves_the_report_pending_digital_signing(self):
        self.viettel.down = True
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        warnings = self.sign_capturing_warnings(report, candidate)

        self.assert_pending_digital_signing(report, warnings)

    def test_a_signature_the_certificate_does_not_verify_leaves_the_report_pending_digital_signing(self):
        self.viettel.signing_key, _der = self_signed("Someone Else", 365)
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        warnings = self.sign_capturing_warnings(report, candidate)

        self.assertFalse(self.digital_signature(report))
        self.assert_pending_digital_signing(report, warnings)

    def test_a_head_of_department_cannot_sign_the_report(self):
        self.complete()
        report = self.report()
        candidate = self.prepare(report)
        before = self.report_state(report)

        with self.assertRaises(UserError) as refused:
            self.sign_reviewed(report, candidate, self.head)

        self.assertEqual(refused.exception.args[0], ROLE_REFUSAL)
        self.assertEqual(self.report_state(report), before)

    def test_the_lab_head_cannot_sign_while_a_result_sent_back_by_a_rejection_waits_for_approval(self):
        lead = self.complete()
        report = self.report()
        self.prepare(report)
        self.reject(report, lead)
        before = self.report_state(report)

        with self.assertRaises(UserError) as refused:
            self.as_person(report, self.lab_head).action_sign()

        self.assertEqual(refused.exception.args[0], UNAPPROVED_REFUSAL)
        self.assertEqual(self.report_state(report), before)

    def test_rejecting_naming_one_printed_result_sends_it_back_and_makes_the_prepared_pdf_obsolete(self):
        lead = self.complete()
        report = self.report()
        signing = self.signing_tasks(report)
        candidate = self.prepare(report)

        self.reject(report, lead)

        self.assert_sent_back(report, candidate, signing, lead)

    def test_rejecting_naming_two_printed_results_sends_both_back(self):
        arsenic = self.add_test()
        lead = self.complete()
        arsenic_result = self.complete(test=arsenic)
        report = self.report()
        signing = self.signing_tasks(report)
        candidate = self.prepare(report)

        self.reject(report, lead | arsenic_result)

        self.assert_sent_back(report, candidate, signing, lead | arsenic_result)

    def assert_rejection_refused(self, lead, results, reason, person, message):
        report = self.report()
        before = (self.report_state(report), self.result_state(lead))

        with self.assertRaises(UserError) as refused:
            self.reject(report, results, reason, person)

        self.assertEqual(refused.exception.args[0], message)
        self.assertEqual((self.report_state(report), self.result_state(lead)), before)

    def test_rejecting_with_a_whitespace_reason_is_refused(self):
        lead = self.complete()
        self.prepare()

        self.assert_rejection_refused(lead, lead, "   ", self.lab_head, "A rejection needs a reason.")

    def test_rejecting_with_a_whitespace_reason_and_no_result_is_refused(self):
        lead = self.complete()
        self.prepare()

        self.assert_rejection_refused(lead, lead.browse(), "   ", self.lab_head, "Name the results to check again.")

    def test_the_reject_dialog_requires_the_results_to_check_again(self):
        form = self.as_person(self.env[MODEL_TEST_REPORT_REJECT], self.lab_head).get_views([(False, "form")])

        arch = etree.fromstring(form["views"]["form"]["arch"])
        required = [field.get("required") for field in arch.iter("field") if field.get("name") == "result_ids"]
        self.assertEqual(required, ["1"])

    def test_a_head_of_department_cannot_reject_the_report(self):
        lead = self.complete()
        self.prepare()

        self.assert_rejection_refused(lead, lead, REASON, self.head, ROLE_REFUSAL)

    def test_rejecting_again_before_the_named_results_are_approved_again_is_refused(self):
        lead = self.complete()
        report = self.report()
        self.prepare(report)
        self.reject(report, lead)

        self.assert_rejection_refused(lead, lead, REASON, self.lab_head, UNAPPROVED_REFUSAL)
        self.assertEqual(len(self.entries(report, "reject")), 1)

    def test_a_report_the_lab_head_rejected_prints_no_signer(self):
        lead = self.complete()
        report = self.report()
        self.prepare(report)

        self.reject(report, lead)

        self.assertEqual(report._print_signers(), [])

    def test_delivering_by_email_records_the_delivery_and_emails_the_pdf_in_the_recipients_language(self):
        recipient = self.recipient(email="lan.mai@anphu.example", lang="vi_VN")
        report = self.issue()

        self.deliver(report)

        self.assertTrue(report.delivered_at)
        self.assertEqual(report.delivered_by_id, self.courier)
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        message = self.delivery_messages(report)
        self.assertEqual(html2plaintext(message.body), f"Phiếu kết quả {report.code} được đính kèm.")
        self.assertEqual(message.attachment_ids, report.attachment_id)
        self.assertEqual(message.notification_ids.res_partner_id, recipient)
        self.assertEqual(message.notification_ids.mail_mail_id.email_to, recipient.email)

    def assert_email_delivery_refused(self, report, message):
        before = self.report_state(report)

        with self.assertRaises(UserError) as refused:
            self.deliver(report)

        self.assertEqual(refused.exception.args[0], message)
        self.assertEqual(self.report_state(report), before)
        self.assertEqual(report.delivery_stage, "waiting")
        self.assertFalse(self.delivery_messages(report))

    def test_delivering_by_email_to_a_recipient_without_an_address_is_refused_without_an_email(self):
        self.recipient()
        report = self.issue()

        self.assert_email_delivery_refused(report, "Mai Thi Lan has no email address to send the report to.")

    def test_delivering_by_email_to_a_bounced_address_is_refused_without_an_email(self):
        self.recipient(email="lan.mai@anphu.example", email_bounced=True)
        report = self.issue()

        self.assert_email_delivery_refused(report, "Mai Thi Lan has no email address to send the report to.")

    def test_a_delivered_report_is_not_delivered_again(self):
        self.recipient(email="lan.mai@anphu.example")
        report = self.issue()
        self.deliver(report)
        before = self.report_state(report)

        with self.assertRaises(UserError) as refused:
            self.deliver(report)

        self.assertEqual(
            refused.exception.args[0], f"Only an issued report not delivered yet can be delivered: {report.code}"
        )
        self.assertEqual(self.report_state(report), before)
        self.assertEqual(len(self.delivery_messages(report)), 1)
        form = self.as_person(self.env[MODEL_TEST_REPORT], self.courier).get_views([(False, "form")])
        (button,) = assert_instance(
            etree.fromstring(form["views"]["form"]["arch"]).xpath(".//button[@name='action_open_delivery']"), list
        )
        self.assertEqual(report.status, "delivered")
        self.assertIn("not can_record_delivery", button.get("invisible", ""))

    def test_the_lab_head_is_offered_no_delivery_and_cannot_record_one(self):
        self.recipient(email="lan.mai@anphu.example")
        report = self.issue()
        before = self.report_state(report)

        with self.assertRaises(AccessError):
            self.as_person(report, self.lab_head).action_record_delivery("Mai Thi Lan")

        self.assertEqual(self.report_state(report), before)
        self.assertFalse(self.delivery_messages(report))
        menus = self.env["ir.ui.menu"].with_user(self.lab_head.user_id)._visible_menu_ids()
        self.assertIn(self.env.ref("sol_laboratory.menu_test_report_to_sign").id, menus)
        self.assertNotIn(self.env.ref("sol_laboratory.menu_test_report_to_deliver").id, menus)
        form = self.as_person(self.env[MODEL_TEST_REPORT], self.lab_head).get_views([(False, "form")])
        self.assertNotIn('name="action_open_delivery"', form["views"]["form"]["arch"])
        self.assertFalse(self.as_person(report, self.lab_head).can_start_delivery)

    def test_a_replaced_report_is_neither_listed_nor_downloaded_on_the_portal(self):
        report = self.issue()
        change = self.raise_on(
            report,
            person=self.courier,
            change="Reissue the report with the customer's new registered name.",
            reason="The customer changed its business registration.",
        )
        self.sign(change)
        version = self.env[MODEL_TEST_REPORT].browse(change.new_document_id)
        self.sign(version)
        self.assertEqual((report.status, version.status), ("replaced", "issued"))

        listing = self.portal_listing()

        self.assertNotIn(report.code, listing)
        self.assertIn(version.code, listing)
        self.assertEqual(self.download(report).status_code, 404)
        self.assertEqual(self.download(version).status_code, 200)
