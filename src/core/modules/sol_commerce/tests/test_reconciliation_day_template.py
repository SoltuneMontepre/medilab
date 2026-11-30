from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import format_date

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_RECONCILIATION_DAY,
    RECONCILIATION_BLOCK_BINDINGS,
    RECONCILIATION_REQUIRED_BINDINGS,
    RECONCILIATION_SCALAR_BINDINGS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_RECONCILIATION_DAY
from odoo.addons.sol_commerce.constants.xml_ids import RECONCILIATION_DAY_REPORT
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE
from odoo.addons.sol_laboratory.constants.report_templates import AVAILABLE
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_conversion import ConversionUnavailable
from odoo.addons.sol_laboratory.tests.editing_service import use_editing_service
from odoo.addons.sol_laboratory.tests.report_case import CONVERSION, PDF, MemoryBucket


@tagged("post_install", "-at_install")
class TestReconciliationDayTemplate(OrderCase):
    """The bucket is in memory and ONLYOFFICE is up and converting."""

    def setUp(self):
        super().setUp()
        self.bucket = MemoryBucket(self)
        use_editing_service(self)
        self.conversion = self.enterContext(patch(CONVERSION, return_value=PDF))
        # The reconciliation day templates of an installed demo are out of the way.
        seeded = self.env[MODEL_REPORT_TEMPLATE].sudo().search([("document_type", "=", DOCUMENT_RECONCILIATION_DAY)])
        seeded.version_ids.filtered(lambda version: version.state == AVAILABLE).action_archive()
        self.day = self.env[MODEL_RECONCILIATION_DAY].create({"day": "2020-06-01"})

    def new_template(self, language="en"):
        return (
            self.env[MODEL_REPORT_TEMPLATE]
            .sudo()
            .create(
                {
                    "name": f"Reconciliation {language}",
                    "language": language,
                    "document_type": DOCUMENT_RECONCILIATION_DAY,
                }
            )
        )

    def available_template(self, language="en"):
        template = self.new_template(language)
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        return template

    def render(self, lang="en_US"):
        report = self.env["ir.actions.report"].with_context(lang=lang)
        return report._render_qweb_pdf(RECONCILIATION_DAY_REPORT, self.day.ids)

    def test_new_template_holds_every_reconciliation_binding(self):
        template = self.new_template()
        docx = self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key]

        self.assertEqual(
            set(report_docx.bindings(docx)), set(RECONCILIATION_SCALAR_BINDINGS) | set(RECONCILIATION_BLOCK_BINDINGS)
        )
        self.assertEqual(report_docx.block_bindings(docx), set(RECONCILIATION_BLOCK_BINDINGS))
        self.assertEqual(template._bindings()["required"], RECONCILIATION_REQUIRED_BINDINGS)

    def test_day_prints_from_the_template_of_the_printing_users_language(self):
        self.available_template("en")
        self.conversion.reset_mock()

        content, kind = self.render()

        self.assertEqual((content, kind), (PDF, "pdf"))
        self.conversion.assert_called_once()
        filled = report_docx.bindings(list(self.bucket.objects.values())[-1])
        self.assertEqual(filled["day"], [format_date(self.env, self.day.day, lang_code="en_US")])
        self.assertEqual(filled["status"], ["Open"])

    def test_failed_conversion_refuses_the_print(self):
        self.available_template("en")
        self.conversion.side_effect = ConversionUnavailable("down")

        with self.assertRaisesRegex(UserError, "could not convert"):
            self.render()

    def test_without_a_template_of_the_language_or_a_bilingual_one_the_built_in_day_prints(self):
        self.available_template("en")
        self.conversion.reset_mock()

        content, _kind = self.render(lang="vi_VN")

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)
