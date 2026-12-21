import io
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, utils
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas

from odoo import fields
from odoo.tests import TransactionCase, tagged
from odoo.tools.pdf import PdfFileReader

from .report_case import CONVERSION
from .report_pdfs import signing_pdf
from .signing_case import self_signed
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_REPORT,
    MODEL_IR_ACTIONS_REPORT,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.constants.xml_ids import AUDIT_REPORT_ACTION, SAMPLE_LABEL_REPORT
from odoo.addons.sol_laboratory.services import demo_watermark, laboratory_bucket, report_stamp
from odoo.addons.sol_laboratory.services.pdf_signing import sign_pdf

# Where Odoo collects the PDF of each record a report prints, answered here without the PDF engine.
PREPARE_STREAMS = "odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf_prepare_streams"
VIETNAMESE = "BẢN DEMO – KHÔNG CÓ GIÁ TRỊ PHÁP LÝ"
ENGLISH = "DEMO COPY – NO LEGAL VALIDITY"


def two_pages():
    """A PDF of an A4 portrait page and an A4 landscape page, each with a line of text."""
    output = io.BytesIO()
    page = canvas.Canvas(output, pagesize=A4, invariant=1)
    page.setFont("Helvetica", 11)
    page.drawString(72, 760, "audit report, page 1")
    page.showPage()
    page.setPageSize(landscape(A4))
    page.setFont("Helvetica", 11)
    page.drawString(72, 520, "audit report, page 2")
    page.showPage()
    page.save()
    return output.getvalue()


class StoredContent:
    """A stored DOCX as converting it reads it."""

    object_key = "contents/report.docx"
    sha256 = "0" * 64

    def sudo(self):
        return self


@tagged("post_install", "-at_install")
class TestDemoWatermark(TransactionCase):
    """On demo data every PDF the laboratory prints but labels carries the demo watermark once, before it is stored or
    digitally signed; a laboratory's own data prints its PDFs as they are."""

    def setUp(self):
        super().setUp()
        self.pdf = two_pages()
        self.enterContext(patch(PREPARE_STREAMS, side_effect=self.streams))
        self.audit_report = self.env[MODEL_AUDIT_REPORT].create(
            {"date_from": fields.Date.today(), "date_to": fields.Date.today()}
        )

    def streams(self, report_ref, data, res_ids=None):
        return {res_id: {"stream": io.BytesIO(self.pdf), "attachment": None} for res_id in res_ids}

    def printing(self):
        return self.env[MODEL_IR_ACTIONS_REPORT].with_context(force_report_rendering=True)

    def print_audit_report(self):
        pdf, report_type = self.printing()._render_qweb_pdf(AUDIT_REPORT_ACTION, self.audit_report.ids)
        self.assertEqual(report_type, "pdf")
        return pdf

    def page_texts(self, pdf):
        return [page.extract_text() for page in PdfFileReader(io.BytesIO(pdf)).pages]

    def assert_watermarked(self, pdf, pages):
        texts = self.page_texts(pdf)
        self.assertEqual(len(texts), pages)
        for text in texts:
            self.assertEqual(text.count(VIETNAMESE), 1)
            self.assertEqual(text.count(ENGLISH), 1)

    def test_a_demo_company_prints_the_watermark_once_on_every_page(self):
        self.env.company.demo_watermark = True

        pdf = self.print_audit_report()

        self.assert_watermarked(pdf, 2)
        self.assertIn("audit report, page 2", self.page_texts(pdf)[1])
        self.assertIs(demo_watermark.stamp(pdf), pdf)
        # A report printed from a PDF already stamped, such as a stored attachment, is not stamped again.
        self.pdf = pdf
        self.assertEqual(self.print_audit_report(), pdf)

    def test_a_laboratory_prints_its_pdfs_as_they_are(self):
        self.env.company.demo_watermark = False

        self.assertEqual(self.print_audit_report(), self.pdf)

    def test_labels_print_without_the_watermark(self):
        self.env.company.demo_watermark = True

        streams, report_type = self.printing()._pre_render_qweb_pdf(SAMPLE_LABEL_REPORT, self.audit_report.ids)

        self.assertEqual(report_type, "pdf")
        self.assertEqual(streams[self.audit_report.id]["stream"].getvalue(), self.pdf)

    def test_a_digitally_signed_pdf_is_never_rewritten(self):
        key, der = self_signed("MediLab Demo", 30)
        signed = sign_pdf(
            self.pdf, [der], lambda digest: key.sign(digest, padding.PKCS1v15(), utils.Prehashed(hashes.SHA256()))
        )

        self.assertIs(demo_watermark.stamp(signed), signed)

    def test_a_converted_document_keeps_its_signature_box_under_the_watermark(self):
        self.env.company.demo_watermark = True
        start = report_stamp.start_marker("ab" * 32)
        box_marker = report_stamp.marker(7)
        converted = signing_pdf(box_marker, start, start=0, box=1)
        self.enterContext(patch.object(laboratory_bucket, "read_address", return_value="https://bucket.lab.example/x"))
        self.enterContext(patch(CONVERSION, return_value=converted))

        pdf = self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(StoredContent(), "report.docx")

        self.assert_watermarked(pdf, 2)
        self.assertEqual(report_stamp.start_page(pdf, start), report_stamp.start_page(converted, start))
        page, box = report_stamp.find_box(pdf, box_marker)
        self.assertEqual((page, box), report_stamp.find_box(converted, box_marker))
        # The prepared PDF drops the start marker and the signatures are stamped in the box; the watermark stays.
        prepared = report_stamp.without_start_marker(pdf, start)
        stamped = report_stamp.stamp(prepared, page, box, [{"image": None, "lines": ["Lab Head", "Level 1"]}])
        self.assert_watermarked(stamped, 2)
        self.assertIn("Lab Head", self.page_texts(stamped)[1])
        self.assertIs(demo_watermark.stamp(stamped), stamped)
