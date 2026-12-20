import io

from reportlab.pdfgen import canvas

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_REGULATION,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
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
    """A regulation, a registration, an accreditation certificate and a testing method, each saved without its file."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.records = (
            cls.env[MODEL_REGULATION].create({"code": "QCVN TEST-FILE", "name": "Bottled drinking waters"}),
            cls.env[MODEL_ACCREDITATION_CERTIFICATE].create(
                {"code": "HS TEST-FILE", "name": "Food testing registration", "kind": "testing_registration"}
            ),
            cls.env[MODEL_ACCREDITATION_CERTIFICATE].create({"code": "VILAS TEST-FILE"}),
            cls.env[MODEL_TESTING_METHOD].create(
                {
                    "code": "TCVN TEST-FILE",
                    "name": "Water quality",
                    "field_id": cls.env[MODEL_TESTING_FIELD].create({"code": "FILE", "name": "Chemistry"}).id,
                }
            ),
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

    def test_a_checksum_a_caller_sends_is_ignored(self):
        record = self.records[0]
        record.write({"document_file": BinaryBytes(_pdf("Issued")), "document_filename": "document.pdf"})
        checksum = record.document_checksum

        record.write({"document_checksum": "incorrect"})
        record.with_context(medilab_document_checksum=True).write({"document_checksum": "incorrect"})

        self.assertEqual(record.document_checksum, checksum)
        defaulted = record.with_context(default_document_checksum="incorrect")
        without_file = defaulted.create({"code": "QCVN TEST-DEFAULT", "name": "Defaulted checksum"})
        with_file = defaulted.create(
            {"code": "QCVN TEST-DEFAULT-PDF", "name": "Defaulted checksum", "document_file": BinaryBytes(_pdf("New"))}
        )
        self.assertFalse(without_file.document_checksum)
        self.assertEqual(with_file.document_checksum, with_file.document_file.checksum)
        for created in (without_file, with_file):
            values = created.log_ids.change_ids.filtered(lambda change: change.field_name == "document_checksum")
            self.assertNotIn("incorrect", values.mapped("old_value") + values.mapped("new_value"))

    def test_replacing_the_pdf_under_the_same_name_is_noted_in_the_history(self):
        for record in self.records:
            with self.subTest(record._name):
                record.write({"document_file": BinaryBytes(_pdf("First")), "document_filename": "document.pdf"})
                first = record.document_checksum
                earlier = record.log_ids.change_ids

                record.write({"document_file": BinaryBytes(_pdf("Second"))})
                record.invalidate_recordset(["log_ids"])

                replaced = (record.log_ids.change_ids - earlier).filtered(
                    lambda change: change.field_name == "document_checksum"
                )
                self.assertTrue(first)
                self.assertNotEqual(record.document_checksum, first)
                self.assertEqual(
                    replaced.mapped(lambda change: (change.old_value, change.new_value)),
                    [(first, record.document_checksum)],
                )
