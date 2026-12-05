import io

from reportlab.pdfgen import canvas

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_QUALITY_REGISTRATION,
    MODEL_REGULATION,
)


def _pdf(text):
    """A one-page PDF that shows the text."""
    output = io.BytesIO()
    page = canvas.Canvas(output)
    page.drawString(72, 720, text)
    page.save()
    return output.getvalue()


@tagged("post_install", "-at_install")
class TestLegalRecordFile(TransactionCase):
    """A regulation, a quality registration and an accreditation certificate, each saved without its file."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.records = (
            cls.env[MODEL_REGULATION].create({"code": "QCVN TEST-FILE", "name": "Bottled drinking waters"}),
            cls.env[MODEL_QUALITY_REGISTRATION].create({"name": "Food testing registration"}),
            cls.env[MODEL_ACCREDITATION_CERTIFICATE].create({"code": "VILAS TEST-FILE"}),
        )

    def test_a_record_without_its_pdf_is_saved_and_found_as_missing_until_one_is_uploaded(self):
        for record in self.records:
            with self.subTest(record._name):
                self.assertTrue(record.document_missing)
                self.assertIn(record, record.search([("document_missing", "=", True)]))

                record.write({"document_file": BinaryBytes(_pdf("Issued")), "document_filename": "document.pdf"})

                self.assertFalse(record.document_missing)
                self.assertNotIn(record, record.search([("document_missing", "=", True)]))

    def test_a_file_that_is_not_a_pdf_is_refused(self):
        for content in (b"PK\x03\x04 not a pdf", b"%PDF-not-a-document"):
            for record in self.records:
                with (
                    self.subTest(record._name, content=content),
                    self.assertRaisesRegex(ValidationError, "must be a PDF"),
                ):
                    record.document_file = BinaryBytes(content)

    def test_replacing_the_pdf_under_the_same_name_is_noted_in_the_history(self):
        record = self.records[0]
        record.write({"document_file": BinaryBytes(_pdf("First")), "document_filename": "document.pdf"})
        first = record.document_checksum

        record.write({"document_file": BinaryBytes(_pdf("Second"))})

        self.assertTrue(first)
        self.assertNotEqual(record.document_checksum, first)
        self.assertIn("document_checksum", record.log_ids.change_ids.mapped("field_name"))
