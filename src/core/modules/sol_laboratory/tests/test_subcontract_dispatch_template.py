from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .editing_service import use_editing_service
from .report_case import CONVERSION, PDF, MemoryBucket
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE
from odoo.addons.sol_laboratory.constants.report_templates import (
    AVAILABLE,
    DISPATCH_BLOCK_BINDINGS,
    DISPATCH_REQUIRED_BINDINGS,
    DISPATCH_SCALAR_BINDINGS,
    DOCUMENT_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.constants.xml_ids import SUBCONTRACT_DISPATCH_REPORT
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_conversion import ConversionUnavailable


@tagged("post_install", "-at_install")
class TestSubcontractDispatchTemplate(DispatchCase):
    """The bucket is in memory and ONLYOFFICE is up and converting."""

    def setUp(self):
        super().setUp()
        self.bucket = MemoryBucket(self)
        use_editing_service(self)
        self.conversion = self.enterContext(patch(CONVERSION, return_value=PDF))
        # The subcontract dispatch templates of an installed demo are out of the way.
        seeded = self.env[MODEL_REPORT_TEMPLATE].sudo().search([("document_type", "=", DOCUMENT_SUBCONTRACT_DISPATCH)])
        seeded.version_ids.filtered(lambda version: version.state == AVAILABLE).action_archive()

    def new_template(self, language="en"):
        return (
            self.env[MODEL_REPORT_TEMPLATE]
            .sudo()
            .create(
                {"name": f"Dispatch {language}", "language": language, "document_type": DOCUMENT_SUBCONTRACT_DISPATCH}
            )
        )

    def available_template(self, language="en"):
        template = self.new_template(language)
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        return template

    def render(self, dispatch, lang="en_US"):
        report = self.env["ir.actions.report"].with_context(lang=lang)
        return report._render_qweb_pdf(SUBCONTRACT_DISPATCH_REPORT, dispatch.ids)

    def test_new_template_holds_every_dispatch_binding(self):
        template = self.new_template()
        docx = self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key]

        self.assertEqual(set(report_docx.bindings(docx)), set(DISPATCH_SCALAR_BINDINGS) | set(DISPATCH_BLOCK_BINDINGS))
        self.assertEqual(report_docx.block_bindings(docx), set(DISPATCH_BLOCK_BINDINGS))
        self.assertEqual(template._bindings()["required"], DISPATCH_REQUIRED_BINDINGS)

    def test_dispatch_prints_from_the_template_without_the_customer(self):
        self.available_template("en")
        dispatch = self.outsource()
        self.conversion.reset_mock()

        content, kind = self.render(dispatch)

        self.assertEqual((content, kind), (PDF, "pdf"))
        self.conversion.assert_called_once()
        docx = list(self.bucket.objects.values())[-1]
        filled = report_docx.bindings(docx)
        self.assertEqual(filled["dispatch_number"], [dispatch.code])
        self.assertEqual(filled["subcontractor"], [self.northern.name])
        self.assertIn(self.sample.code, filled["tests"][0])
        self.assertNotIn(self.customer.name, " ".join(text for texts in filled.values() for text in texts))

    def test_printing_users_language_chooses_the_template_and_else_the_bilingual_one(self):
        bilingual = self.available_template("bilingual")
        vietnamese = self.available_template("vi")
        dispatch = self.outsource()

        self.assertEqual(dispatch.with_context(lang="vi_VN")._template_version().template_id, vietnamese)
        self.assertEqual(dispatch.with_context(lang="en_US")._template_version().template_id, bilingual)

    def test_failed_conversion_refuses_the_print(self):
        self.available_template("en")
        dispatch = self.outsource()
        self.conversion.side_effect = ConversionUnavailable("down")

        with self.assertRaisesRegex(UserError, "could not convert"):
            self.render(dispatch)

    def test_without_an_available_template_the_built_in_dispatch_prints(self):
        self.new_template("en")
        dispatch = self.outsource()
        self.conversion.reset_mock()

        content, _kind = self.render(dispatch)

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)
