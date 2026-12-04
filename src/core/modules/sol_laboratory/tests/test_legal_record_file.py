from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_QUALITY_REGISTRATION,
    MODEL_REGULATION,
)

PDF = b"%PDF-1.4\n%%EOF\n"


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

                record.write({"document_file": BinaryBytes(PDF), "document_filename": "document.pdf"})

                self.assertFalse(record.document_missing)
                self.assertNotIn(record, record.search([("document_missing", "=", True)]))

    def test_a_file_that_is_not_a_pdf_is_refused(self):
        for record in self.records:
            with self.subTest(record._name), self.assertRaisesRegex(ValidationError, "must be a PDF"):
                record.document_file = BinaryBytes(b"PK\x03\x04 not a pdf")
