from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_QUOTATION,
    QUOTATION_BLOCK_BINDINGS,
    QUOTATION_REQUIRED_BINDINGS,
    QUOTATION_SCALAR_BINDINGS,
)
from odoo.addons.sol_commerce.constants.xml_ids import QUOTATION_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE
from odoo.addons.sol_laboratory.constants.report_templates import AVAILABLE
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.tests.editing_service import use_editing_service
from odoo.addons.sol_laboratory.tests.report_case import CONVERSION, PDF, MemoryBucket


@tagged("post_install", "-at_install")
class TestQuotationTemplate(OrderCase):
    """The bucket is in memory and ONLYOFFICE is up and converting."""

    def setUp(self):
        super().setUp()
        self.bucket = MemoryBucket(self)
        use_editing_service(self)
        self.conversion = self.enterContext(patch(CONVERSION, return_value=PDF))
        # The quotation templates of an installed demo are out of the way.
        seeded = self.env[MODEL_REPORT_TEMPLATE].sudo().search([("document_type", "=", DOCUMENT_QUOTATION)])
        seeded.version_ids.filtered(lambda version: version.state == AVAILABLE).action_archive()

    def new_template(self, language="en", document_type=DOCUMENT_QUOTATION):
        return (
            self.env[MODEL_REPORT_TEMPLATE]
            .sudo()
            .create({"name": f"Quotation {language}", "language": language, "document_type": document_type})
        )

    def available_template(self, language="en"):
        template = self.new_template(language)
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        return template

    def render(self, order):
        return self.env["ir.actions.report"]._render_qweb_pdf(QUOTATION_REPORT, order.ids)

    def filled(self):
        """The bindings of the DOCX stored last, which is the one converted."""
        return report_docx.bindings(list(self.bucket.objects.values())[-1])

    def test_new_template_holds_every_quotation_binding_and_needs_only_the_required_ones(self):
        template = self.new_template()
        docx = self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key]

        self.assertEqual(
            set(report_docx.bindings(docx)), set(QUOTATION_SCALAR_BINDINGS) | set(QUOTATION_BLOCK_BINDINGS)
        )
        self.assertEqual(report_docx.block_bindings(docx), set(QUOTATION_BLOCK_BINDINGS))
        self.assertEqual(template._bindings()["required"], QUOTATION_REQUIRED_BINDINGS)

    def test_quotation_prints_from_the_available_template_of_the_contacts_language(self):
        self.available_template("en")
        order = self.make_quotable_order()
        order.partner_id.lang = "en_US"
        self.conversion.reset_mock()

        content, kind = self.render(order)

        self.assertEqual((content, kind), (PDF, "pdf"))
        self.conversion.assert_called_once()
        filled = self.filled()
        self.assertEqual(filled["customer_name"], [order.partner_id.commercial_partner_id.name])
        self.assertEqual(filled["quotation_number"], [order.name])
        self.assertIn(order.order_line[0].label, filled["lines"][0])

    def test_sent_quotation_prints_its_own_number(self):
        self.available_template("en")
        order = self.make_quotable_order()
        order.with_user(self.sales).action_send_quotation()

        self.render(order)

        self.assertEqual(self.filled()["quotation_number"], [order._latest_quotation().code])

    def test_vietnamese_contact_gets_the_vietnamese_template_and_else_the_bilingual_one(self):
        bilingual = self.available_template("bilingual")
        order = self.make_quotable_order()
        order.partner_id.lang = "vi_VN"
        self.assertEqual(order._quotation_template_version().template_id, bilingual)

        vietnamese = self.available_template("vi")
        self.assertEqual(order._quotation_template_version().template_id, vietnamese)
        order.partner_id.lang = "en_US"
        self.assertEqual(order._quotation_template_version().template_id, bilingual)

    def test_without_an_available_template_the_built_in_quotation_prints(self):
        self.new_template("en")
        order = self.make_quotable_order()
        self.conversion.reset_mock()

        content, _kind = self.render(order)

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)

    def test_test_report_template_never_prints_a_quotation(self):
        template = self.new_template("en", document_type="test_report")
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        order = self.make_quotable_order()

        self.assertFalse(order._quotation_template_version())
        with self.assertRaisesRegex(UserError, "keeps its document"):
            template.write({"document_type": DOCUMENT_QUOTATION})

    def test_lines_are_numbered_and_the_discount_column_prints_only_with_a_discount(self):
        order = self.make_quotable_order()
        labels = order._quotation_labels_in(("en_US",))

        _kind, header, rows, _widths, _aligns = order._quotation_binding_values(("en_US",))["lines"][0]
        self.assertEqual(header[0], "No.")
        self.assertNotIn(labels["discount"], header)
        self.assertEqual([row[0] for row in rows], [str(number) for number in range(1, len(rows) + 1)])

        order.order_line[0].discount = 10
        _kind, header, _rows, _widths, _aligns = order._quotation_binding_values(("en_US",))["lines"][0]
        self.assertIn(labels["discount"], header)
