from odoo.tests import HttpCase, tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice


@tagged("post_install", "-at_install")
class TestInvoiceTitle(InvoicingCase, HttpCase):
    """A posted advance invoice, paid in full, that was never emailed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice = post_legacy_advance_invoice(cls.order)
        payment = cls.env["account.payment"].create_pending_payment(cls.invoice, cls.invoice.amount_total, "cash")
        payment.action_post()
        cls.customer = cls.portal_user("khach.title", cls.partner)

    def assert_titled_as_invoice(self, document: str):
        self.assertNotIn("Proforma", document)
        self.assertRegex(document, r"<span>\s*Invoice\s*</span>")

    def test_the_paid_invoice_is_posted_and_has_no_stored_pdf(self):
        self.assertEqual(self.invoice.state, "posted")
        self.assertIn(self.invoice.payment_state, ("paid", "in_payment"))
        self.assertFalse(self.invoice.invoice_pdf_report_id)

    def test_the_portal_shows_a_posted_invoice_as_an_invoice(self):
        self.authenticate(self.customer.login, self.customer.login)

        shown = self.url_open(f"/my/invoices/{self.invoice.id}?report_type=html")

        self.assertEqual(shown.status_code, 200)
        self.assert_titled_as_invoice(shown.text)

    def test_the_downloaded_posted_invoice_is_an_invoice(self):
        self.authenticate(self.customer.login, self.customer.login)

        downloaded = self.url_open(f"/my/invoices/{self.invoice.id}?report_type=pdf&download=true")

        self.assertEqual(downloaded.status_code, 200)
        disposition = downloaded.headers.get("Content-Disposition", "")
        self.assertIn(self.invoice._get_invoice_report_filename(), disposition)
        self.assertNotIn("proforma", disposition)
        # Tests render reports as HTML instead of calling wkhtmltopdf.
        self.assert_titled_as_invoice(downloaded.text)
