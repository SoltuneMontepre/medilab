from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT, MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.english_visitor import EnglishVisitor

# The mark of the warning a report's verification page gives while the report is being corrected.
CORRECTION_WARNING = 'data-verification="correction"'
ISSUED = "The laboratory issued this report."


@tagged("post_install", "-at_install")
class TestReportVerificationCorrection(EnglishVisitor, ChangeRequestCase):
    """Once the lab head approves a change request on an issued report, the report's verification page still shows
    the report and its PDF, and warns that it is being corrected and a replacement will be issued, until the
    replacement is issued."""

    def page(self, report):
        return self.url_open(f"/verify/{assert_instance(report.sudo().verification_token, str)}")

    def issued(self):
        self.complete()
        report = self.report()
        self.sign(report)
        return report

    def assert_correcting(self, report, request):
        page = self.page(report)
        self.assertIn(f"This report is being corrected under change request <strong>{request.code}</strong>", page.text)
        self.assertIn(CORRECTION_WARNING, page.text)
        self.assertIn(ISSUED, page.text)
        self.assertIn(assert_instance(report.code, str), page.text)
        pdf = self.url_open(f"/verify/{report.sudo().verification_token}/pdf")
        self.assertEqual(pdf.content, bytes(report.attachment_id.raw))

    def test_a_change_request_not_approved_gives_no_warning(self):
        report = self.issued()
        request = self.raise_on(
            report,
            person=self.courier,
            change="Reissue the report with the customer's new registered name.",
            reason="The customer changed its business registration.",
        )

        page = self.page(report)

        self.assertEqual(request.status, "requested")
        self.assertIn(ISSUED, page.text)
        self.assertNotIn(CORRECTION_WARNING, page.text)
        self.as_person(request, self.lab_head).action_reject("The registered name did not change.")
        self.assertEqual(request.status, "rejected")
        self.assertNotIn(CORRECTION_WARNING, self.page(report).text)

    def test_a_correction_warns_from_its_approval_until_the_replacement_is_issued(self):
        lead = self.complete()
        self.sign()
        report = self.report()
        correction = self.raise_on(lead)
        report_change = correction.report_change_request_id
        self.assertNotIn(CORRECTION_WARNING, self.page(report).text)

        self.sign(report_change)

        # The corrected result is not approved yet, so the approved request waits to make the replacement.
        self.assertEqual((report_change.status, report.status), ("approved", "issued"))
        self.assert_correcting(report, report_change)
        self.sign(correction)
        version = self.env[MODEL_TEST_RESULT].browse(correction.new_document_id)
        self.as_person(version, self.tester).write({"value": 0.006, "conclusion": "pass"})
        self.send(version)
        self.approve(version)
        replacement = self.env[MODEL_TEST_REPORT].browse(report_change.new_document_id)
        self.assertEqual((report_change.status, replacement.status), ("applied", "draft"))
        self.assert_correcting(report, report_change)

        self.sign(replacement)

        page = self.page(report)
        self.assertEqual(report.status, "replaced")
        self.assertNotIn(CORRECTION_WARNING, page.text)
        self.assertIn(f"This report was replaced by report <strong>{replacement.code}</strong>", page.text)

    def test_a_report_sent_to_the_customer_warns_while_its_replacement_waits(self):
        report = self.issued()
        self.deliver_report(report)
        request = self.raise_on(
            report,
            person=self.courier,
            change="Reissue the report with the customer's new registered name.",
            reason="The customer changed its business registration.",
        )

        self.sign(request)

        self.assertEqual((request.status, report.status), ("applied", "delivered"))
        self.assert_correcting(report, request)
