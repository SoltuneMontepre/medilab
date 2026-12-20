from unittest.mock import patch

from odoo.tests import tagged

from .signing_case import SigningCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.constants.signing import PUBLIC_URL_VARIABLE
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.english_visitor import EnglishVisitor


@tagged("post_install", "-at_install")
class TestReportVerification(EnglishVisitor, SigningCase):
    """Whoever holds a printed test report scans its QR code and opens the report's own page on the public verification
    site, without signing in."""

    def page(self, report):
        return self.url_open(f"/verify/{assert_instance(report.sudo().verification_token, str)}")

    def replace(self, report):
        """Mark the issued report replaced by an issued second version, as issuing a replacement does."""
        replacement = (
            self.env[MODEL_TEST_REPORT]
            .sudo()
            .create(
                {
                    "request_id": report.request_id.id,
                    "language": report.language,
                    "version": 2,
                    "replaces_id": report.id,
                    "code": "00099.2612/KQ-VTT",
                    "status": "issued",
                }
            )
        )
        report.sudo().status = "replaced"
        return replacement

    def test_each_report_has_its_own_random_token_of_128_bits(self):
        self.complete()
        report = self.report().sudo()
        token = assert_instance(report.verification_token, str)
        # 16 random bytes, base64 encoded without padding.
        self.assertGreaterEqual(len(token), 22)
        replacement = self.replace(report)
        self.assertNotEqual(replacement.verification_token, token)

    def test_scanning_an_issued_report_opens_its_page_and_its_issued_pdf_without_signing_in(self):
        report = self.issue()

        page = self.page(report)

        self.assertEqual(page.status_code, 200)
        self.assertIn(report.code, page.text)
        self.assertIn("The laboratory issued this report.", page.text)
        self.assertIn("Issued", page.text)
        # Digital signing is on, so the page checks the stored PDF.
        self.assertEqual(page.text.count(">Passed<"), 3)
        pdf = self.url_open(f"/verify/{report.sudo().verification_token}/pdf")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf.content, bytes(report.attachment_id.raw))
        self.assertIn("inline", pdf.headers["Content-Disposition"])
        download = self.url_open(f"/verify/{report.sudo().verification_token}/pdf?download=1")
        self.assertIn("attachment", download.headers["Content-Disposition"])

    def test_a_report_issued_without_digital_signing_shows_no_checks(self):
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)
        report = self.issue()

        page = self.page(report)

        self.assertEqual(report.status, "issued")
        self.assertIn("without a digital signature", page.text)
        self.assertNotIn(">Passed<", page.text)

    def test_a_report_not_issued_shows_only_that(self):
        self.complete()
        report = self.report()
        self.prepare(report)

        page = self.page(report)

        self.assertEqual(page.status_code, 200)
        self.assertIn("This test report is not issued yet.", page.text)
        self.assertNotIn(assert_instance(report.code, str), page.text)
        self.assertNotIn(self.customer.partner_id.name, page.text)
        self.assertEqual(self.url_open(f"/verify/{report.sudo().verification_token}/pdf").status_code, 404)

    def test_a_report_sent_to_the_customer_shows_as_issued_and_nothing_of_its_delivery(self):
        report = self.issue()
        report.sudo().write({"status": "delivered", "delivered_at": "2026-12-01 03:00:00"})

        page = self.page(report)

        self.assertEqual(page.status_code, 200)
        self.assertIn("The laboratory issued this report.", page.text)
        self.assertIn("Issued", page.text)
        self.assertNotIn("Sent to Customer", page.text)
        pdf = self.url_open(f"/verify/{report.sudo().verification_token}/pdf")
        self.assertEqual(pdf.content, bytes(report.attachment_id.raw))

    def test_a_replaced_report_warns_and_gives_the_replacements_number(self):
        report = self.issue()
        replacement = self.replace(report)

        page = self.page(report)

        self.assertIn(f"This report was replaced by report <strong>{replacement.code}</strong>", page.text)
        self.assertIn(report.code, page.text)
        pdf = self.url_open(f"/verify/{report.sudo().verification_token}/pdf")
        self.assertEqual(pdf.content, bytes(report.attachment_id.raw))

    def test_an_unknown_token_reveals_nothing(self):
        report = self.issue()

        page = self.url_open("/verify/not-a-report-token")

        self.assertEqual(page.status_code, 404)
        self.assertIn("No test report matches this address.", page.text)
        self.assertNotIn(report.code, page.text)
        self.assertNotIn(self.customer.partner_id.name, page.text)
        self.assertEqual(self.url_open("/verify/not-a-report-token/pdf").status_code, 404)

    def test_the_upload_page_stays(self):
        page = self.url_open("/verify")
        self.assertEqual(page.status_code, 200)
        self.assertIn('enctype="multipart/form-data"', page.text)

    def test_the_prepared_pdf_prints_the_qr_beside_the_number(self):
        self.complete()
        report = self.report()
        candidate = self.prepare(report)

        docx = self.bucket.objects[candidate.sudo().docx_version_id.content_id.object_key]
        body = report_docx._parts(docx)[report_docx.BODY]
        qr = next(control for name, control in report_docx._controls(body) if name == "verification_qr")
        number = next(control for name, control in report_docx._controls(body) if name == "report_number")
        self.assertIsNotNone(next(qr.iter(f"{{{report_docx.WP}}}inline"), None))
        # The QR stands in the same row of the head as the number.
        self.assertEqual(next(qr.iterancestors(report_docx._w("tr"))), next(number.iterancestors(report_docx._w("tr"))))

    def test_the_built_in_report_prints_the_qr_of_its_address(self):
        self.complete()
        report = self.report()
        printing = self.env["ir.actions.report"]
        html = printing._render_qweb_html(TEST_REPORT_REPORT, report.ids)[0].decode()

        self.assertIn('class="medilab_verification_qr"', html)
        self.assertTrue(report._verification_url().endswith(f"/verify/{report.sudo().verification_token}"))
        self.assertEqual(
            report._verification_qr(),
            printing.barcode("QR", report._verification_url(), width=300, height=300, barLevel="M"),
        )

    def test_a_report_prints_the_public_address_when_web_base_url_is_still_localhost(self):
        # Odoo keeps web.base.url at localhost until an administrator signs in, and the signing job has no request.
        self.env["ir.config_parameter"].set_str("web.base.url", "http://localhost:8069")
        with patch.dict("os.environ", {PUBLIC_URL_VARIABLE: "https://lims.example.com/"}):
            report = self.issue()
            address = f"https://lims.example.com/verify/{report.sudo().verification_token}"
            printing = self.env["ir.actions.report"]
            html = printing._render_qweb_html(TEST_REPORT_REPORT, report.ids)[0].decode()

            self.assertEqual(report._verification_url(), address)
            self.assertEqual(
                report._verification_qr(), printing.barcode("QR", address, width=300, height=300, barLevel="M")
            )
            self.assertIn("https://lims.example.com/verify", html)
            self.assertNotIn("localhost:8069/verify", html)

    def test_without_a_public_address_a_report_gives_web_base_url(self):
        self.complete()
        report = self.report()
        self.env["ir.config_parameter"].set_str("web.base.url", "https://lims.example.org")
        with patch.dict("os.environ", {PUBLIC_URL_VARIABLE: ""}):
            self.assertEqual(
                report._verification_url(), f"https://lims.example.org/verify/{report.sudo().verification_token}"
            )
