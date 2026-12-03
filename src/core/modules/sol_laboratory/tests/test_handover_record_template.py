import io
import zipfile
from unittest.mock import patch

from PIL import Image

from odoo.tests import tagged

from .editing_service import use_editing_service
from .report_case import CONVERSION, PDF, MemoryBucket
from .request_case import RequestCase
from .signing_ready import sign_shown
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE
from odoo.addons.sol_laboratory.constants.report_templates import (
    AVAILABLE,
    DOCUMENT_HANDOVER_RECORD,
    HANDOVER_BLOCK_BINDINGS,
    HANDOVER_REQUIRED_BINDINGS,
    HANDOVER_SCALAR_BINDINGS,
)
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_conversion import ConversionUnavailable


def signature_png():
    """A handwritten signature as the phone sends it: a wide PNG."""
    stream = io.BytesIO()
    Image.new("RGB", (300, 100), "white").save(stream, "PNG")
    return stream.getvalue()


@tagged("post_install", "-at_install")
class TestHandoverRecordTemplate(RequestCase):
    """The bucket is in memory and ONLYOFFICE is up and converting."""

    def setUp(self):
        super().setUp()
        self.bucket = MemoryBucket(self)
        use_editing_service(self)
        self.conversion = self.enterContext(patch(CONVERSION, return_value=PDF))
        # The handover record templates of an installed demo are out of the way.
        seeded = self.env[MODEL_REPORT_TEMPLATE].sudo().search([("document_type", "=", DOCUMENT_HANDOVER_RECORD)])
        seeded.version_ids.filtered(lambda version: version.state == AVAILABLE).action_archive()

    def new_template(self, language="en"):
        return (
            self.env[MODEL_REPORT_TEMPLATE]
            .sudo()
            .create({"name": f"Handover {language}", "language": language, "document_type": DOCUMENT_HANDOVER_RECORD})
        )

    def available_template(self, language="en"):
        template = self.new_template(language)
        template.version_ids.action_preview()
        template.version_ids.action_make_available()
        return template

    def render(self, record):
        return self.env["ir.actions.report"]._render_qweb_pdf(HANDOVER_RECORD_REPORT, record.ids)

    def last_docx(self):
        return list(self.bucket.objects.values())[-1]

    def pictures(self, docx):
        with zipfile.ZipFile(io.BytesIO(docx)) as package:
            return {name for name in package.namelist() if name.startswith("word/media/")}

    def template_pictures(self, template):
        """The pictures of the template's own DOCX: the laboratory's logo in its letterhead."""
        return self.pictures(self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key])

    def test_new_template_holds_every_handover_binding(self):
        template = self.new_template()
        docx = self.bucket.objects[template.file_id.current_version_id.sudo().content_id.object_key]

        self.assertEqual(set(report_docx.bindings(docx)), set(HANDOVER_SCALAR_BINDINGS) | set(HANDOVER_BLOCK_BINDINGS))
        self.assertEqual(report_docx.block_bindings(docx), set(HANDOVER_BLOCK_BINDINGS))
        self.assertEqual(template._bindings()["required"], HANDOVER_REQUIRED_BINDINGS)

    def test_signed_record_prints_from_the_template_with_the_customers_signature(self):
        template = self.available_template("en")
        record = self.handover_for(self.sample)
        self.conversion.reset_mock()

        sign_shown(record, signature_png())

        self.conversion.assert_called_once()
        self.assertEqual(bytes(record.attachment_id.raw), PDF)
        docx = self.last_docx()
        filled = report_docx.bindings(docx)
        self.assertEqual(filled["record_number"], [record.code])
        self.assertIn(self.sample.code, filled["samples"][0])
        self.assertIn("Tran Van Khach", filled["signatures"][0])
        with zipfile.ZipFile(io.BytesIO(docx)) as package:
            relationships = package.read("word/_rels/document.xml.rels").decode()
            types = package.read("[Content_Types].xml").decode()
        signatures = self.pictures(docx) - self.template_pictures(template)
        self.assertEqual(len(signatures), 1)
        self.assertIn(signatures.pop().removeprefix("word/"), relationships)
        self.assertIn('Extension="png"', types)
        drawings = report_docx._parts(docx)["word/document.xml"].iter(f"{{{report_docx.WP}}}docPr")
        identifiers = [drawing.get("id") for drawing in drawings]
        self.assertEqual(len(identifiers), len(set(identifiers)))

    def test_signature_that_is_no_picture_leaves_the_room_to_sign_empty(self):
        template = self.available_template("en")
        record = self.handover_for(self.sample)

        sign_shown(record, b"signature-bytes")

        self.assertEqual(self.pictures(self.last_docx()), self.template_pictures(template))
        self.assertEqual(record.status, "signed")

    def test_record_is_signed_with_the_built_in_layout_while_onlyoffice_does_not_convert(self):
        self.available_template("en")
        record = self.handover_for(self.sample)
        self.conversion.side_effect = ConversionUnavailable("down")

        sign_shown(record, signature_png())

        self.assertEqual(record.status, "signed")
        self.assertNotEqual(bytes(record.attachment_id.raw), PDF)

    def test_without_an_available_template_the_built_in_record_prints(self):
        self.new_template("en")
        record = self.handover_for(self.sample)
        self.conversion.reset_mock()

        content, _kind = self.render(record)

        self.conversion.assert_not_called()
        self.assertNotEqual(content, PDF)

    def test_vietnamese_customer_gets_the_vietnamese_template_and_else_the_bilingual_one(self):
        bilingual = self.available_template("bilingual")
        record = self.handover_for(self.sample)
        self.customer.partner_id.lang = "vi_VN"
        self.assertEqual(record._template_version().template_id, bilingual)

        vietnamese = self.available_template("vi")
        self.assertEqual(record._template_version().template_id, vietnamese)
