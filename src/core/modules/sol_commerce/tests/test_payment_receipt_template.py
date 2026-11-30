from unittest.mock import patch

from odoo.tests import tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice
from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_PAYMENT_RECEIPT,
    RECEIPT_BLOCK_BINDINGS,
    RECEIPT_REQUIRED_BINDINGS,
    RECEIPT_SCALAR_BINDINGS,
)
from odoo.addons.sol_commerce.constants.xml_ids import PAYMENT_RECEIPT_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE
from odoo.addons.sol_laboratory.constants.report_templates import AVAILABLE
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_conversion import ConversionUnavailable
from odoo.addons.sol_laboratory.tests.editing_service import use_editing_service
from odoo.addons.sol_laboratory.tests.report_case import CONVERSION, PDF, MemoryBucket


@tagged("post_install", "-at_install")
class TestPaymentReceiptTemplate(InvoicingCase):
    """The bucket is in memory and ONLYOFFICE is up and converting."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.invoice = post_legacy_advance_invoice(cls.order)

    def setUp(self):
        super().setUp()
        self.bucket = MemoryBucket(self)
        use_editing_service(self)
        self.conversion = self.enterContext(patch(CONVERSION, return_value=PDF))
        # The payment receipt templates of an installed demo are out of the way.
        seeded = self.env[MODEL_REPORT_TEMPLATE].sudo().search([("document_type", "=", DOCUMENT_PAYMENT_RECEIPT)])
        seeded.version_ids.filtered(lambda version: version.state == AVAILABLE).action_archive()

    def new_template(self, language="en"):
        return (
            self.env[MODEL_REPORT_TEMPLATE]
            .sudo()
            .create({"name": f"Receipt {language}", "language": language, "document_type": DOCUMENT_PAYMENT_RECEIPT})
        )

    def available_template(self, language="en"):
        template = self.new_template(language)
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        return template

    def paid(self, amount=1_000_000, method="cash"):
        payment = self.env["account.payment"].create_pending_payment(self.invoice, amount, method)
        payment.action_post()
        return payment

    def render(self, payment):
        return self.env["ir.actions.report"]._render_qweb_pdf(PAYMENT_RECEIPT_REPORT, payment.ids)

    def test_new_template_holds_every_receipt_binding(self):
        template = self.new_template()
        docx = self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key]

        self.assertEqual(set(report_docx.bindings(docx)), set(RECEIPT_SCALAR_BINDINGS) | set(RECEIPT_BLOCK_BINDINGS))
        self.assertEqual(report_docx.block_bindings(docx), set(RECEIPT_BLOCK_BINDINGS))
        self.assertEqual(template._bindings()["required"], RECEIPT_REQUIRED_BINDINGS)

    def test_receipt_prints_from_the_template_of_the_customers_language(self):
        self.partner.lang = "en_US"
        self.available_template("en")
        payment = self.paid()
        self.conversion.reset_mock()

        content, kind = self.render(payment)

        self.assertEqual((content, kind), (PDF, "pdf"))
        self.conversion.assert_called_once()
        filled = report_docx.bindings(list(self.bucket.objects.values())[-1])
        self.assertEqual(filled["receipt_number"], [payment.name])
        self.assertEqual(filled["payment_method"], ["Cash"])
        self.assertIn(self.invoice.name, filled["invoices"][0])

    def test_receipt_prints_with_the_built_in_layout_while_onlyoffice_does_not_convert(self):
        self.partner.lang = "en_US"
        self.available_template("en")
        payment = self.paid()
        self.conversion.side_effect = ConversionUnavailable("down")

        content, _kind = self.render(payment)

        self.assertNotEqual(content, PDF)

    def test_without_an_available_template_the_built_in_receipt_prints(self):
        self.new_template("en")
        payment = self.paid()
        self.conversion.reset_mock()

        content, _kind = self.render(payment)

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)
