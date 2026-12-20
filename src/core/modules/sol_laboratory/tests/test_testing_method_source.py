import io

from reportlab.pdfgen import canvas

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import MODEL_TESTING_FIELD, MODEL_TESTING_METHOD


def _pdf():
    """A one-page PDF of a method's text."""
    output = io.BytesIO()
    page = canvas.Canvas(output)
    page.drawString(72, 720, "Method")
    page.save()
    return output.getvalue()


@tagged("post_install", "-at_install")
class TestTestingMethodSource(TransactionCase):
    """A testing method says whether it is a standard or an in-house method and where its text is found."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.testing_field = cls.env[MODEL_TESTING_FIELD].create({"code": "SRC", "name": "Chemistry"})

    def create_method(self, code, **values):
        return self.env[MODEL_TESTING_METHOD].create(
            {"code": code, "name": "Water quality", "field_id": self.testing_field.id, **values}
        )

    def test_a_new_method_is_a_standard(self):
        method = self.create_method("TCVN SRC-1")

        self.assertEqual(method.origin, "standard")

    def test_an_in_house_method_keeps_the_standard_it_refers_to(self):
        method = self.create_method("PTN-SRC-1", origin="in_house", reference_standard="TCVN 10912:2015")

        self.assertEqual(method.reference_standard, "TCVN 10912:2015")
        self.assertFalse(method.source_missing)

    def test_a_standard_keeps_no_reference_standard(self):
        method = self.create_method("PTN-SRC-2", origin="in_house", reference_standard="TCVN 10912:2015")

        method.origin = "standard"

        self.assertFalse(method.reference_standard)
        created = self.create_method("TCVN SRC-2", reference_standard="TCVN 10912:2015")
        self.assertFalse(created.reference_standard)

    def test_a_standard_is_warned_about_until_it_has_its_official_text_or_its_pdf(self):
        method = self.create_method("TCVN SRC-3")
        self.assertTrue(method.source_missing)
        self.assertIn(method, method.search([("source_missing", "=", True)]))

        method.official_url = "https://tieuchuan.vn/tcvn-src-3"
        self.assertFalse(method.source_missing)

        method.official_url = False
        method.write({"document_file": BinaryBytes(_pdf()), "document_filename": "method.pdf"})
        self.assertFalse(method.source_missing)
        self.assertNotIn(method, method.search([("source_missing", "=", True)]))

    def test_an_in_house_method_is_warned_about_until_it_has_a_reference_standard_or_its_pdf(self):
        method = self.create_method("PTN-SRC-3", origin="in_house")
        self.assertTrue(method.source_missing)

        method.official_url = "https://example.com/procedure"
        self.assertTrue(method.source_missing)

        method.reference_standard = "TCVN 10912:2015"
        self.assertFalse(method.source_missing)

        method.reference_standard = False
        method.write({"document_file": BinaryBytes(_pdf()), "document_filename": "procedure.pdf"})
        self.assertFalse(method.source_missing)

    def test_an_official_text_that_is_not_a_web_address_is_refused(self):
        method = self.create_method("TCVN SRC-4")

        with self.assertRaisesRegex(ValidationError, "must be a web address"):
            method.official_url = "tieuchuan.vn/tcvn-src-4"
