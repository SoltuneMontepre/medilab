from unittest.mock import patch

from odoo.tests import tagged

from .invoicing_case import InvoicingCase, post_legacy_advance_invoice
from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_INVOICE,
    INVOICE_BLOCK_BINDINGS,
    INVOICE_REQUIRED_BINDINGS,
    INVOICE_SCALAR_BINDINGS,
)
from odoo.addons.sol_commerce.constants.xml_ids import INVOICE_REPORTS
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE
from odoo.addons.sol_laboratory.constants.report_templates import AVAILABLE
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_conversion import ConversionUnavailable
from odoo.addons.sol_laboratory.tests.editing_service import use_editing_service
from odoo.addons.sol_laboratory.tests.report_case import CONVERSION, PDF, MemoryBucket


@tagged("post_install", "-at_install")
class TestInvoiceTemplate(InvoicingCase):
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
        # The invoice templates of an installed demo are out of the way.
        seeded = self.env[MODEL_REPORT_TEMPLATE].sudo().search([("document_type", "=", DOCUMENT_INVOICE)])
        seeded.version_ids.filtered(lambda version: version.state == AVAILABLE).action_archive()

    def new_template(self, language="en"):
        return (
            self.env[MODEL_REPORT_TEMPLATE]
            .sudo()
            .create({"name": f"Invoice {language}", "language": language, "document_type": DOCUMENT_INVOICE})
        )

    def available_template(self, language="en"):
        template = self.new_template(language)
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        return template

    def render(self, invoice, report=INVOICE_REPORTS[0]):
        return self.env["ir.actions.report"]._render_qweb_pdf(report, invoice.ids)

    def test_new_template_holds_every_invoice_binding(self):
        template = self.new_template()
        docx = self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key]

        self.assertEqual(set(report_docx.bindings(docx)), set(INVOICE_SCALAR_BINDINGS) | set(INVOICE_BLOCK_BINDINGS))
        self.assertEqual(report_docx.block_bindings(docx), set(INVOICE_BLOCK_BINDINGS))
        self.assertEqual(template._bindings()["required"], INVOICE_REQUIRED_BINDINGS)

    def test_both_invoice_prints_come_from_the_template_of_the_customers_language(self):
        self.partner.lang = "en_US"
        self.available_template("en")

        for report in INVOICE_REPORTS:
            with self.subTest(report=report):
                self.conversion.reset_mock()
                content, kind = self.render(self.invoice, report)
                self.assertEqual((content, kind), (PDF, "pdf"))
                self.conversion.assert_called_once()
        filled = report_docx.bindings(list(self.bucket.objects.values())[-1])
        self.assertEqual(filled["invoice_number"], [self.invoice.name])
        self.assertEqual(filled["invoice_kind"], ["Advance"])
        self.assertEqual(filled["customer_name"], [self.partner.commercial_partner_id.name])

    def test_journal_entry_that_is_no_laboratory_invoice_keeps_the_built_in_layout(self):
        self.partner.lang = "en_US"
        self.available_template("en")
        self.invoice.sudo().invoice_kind = False
        self.conversion.reset_mock()

        content, _kind = self.render(self.invoice)

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)

    def test_invoice_prints_with_the_built_in_layout_while_onlyoffice_does_not_convert(self):
        self.partner.lang = "en_US"
        self.available_template("en")
        self.conversion.side_effect = ConversionUnavailable("down")

        content, _kind = self.render(self.invoice)

        self.assertNotEqual(content, PDF)

    def test_without_an_available_template_the_built_in_invoice_prints(self):
        self.new_template("en")
        self.conversion.reset_mock()

        content, _kind = self.render(self.invoice)

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)
