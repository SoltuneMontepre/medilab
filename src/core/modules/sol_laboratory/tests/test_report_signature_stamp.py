import io
import zipfile

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.pdf import PdfFileReader

from .report_pdfs import report_pdf
from .report_preparation_case import ReportPreparationCase
from .signing_ready import SIGNATURE_PNG
from odoo.addons.sol_laboratory.services.report_stamp import box_size
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestReportSignatureStamp(ReportPreparationCase):
    """The report prints the signature images of whoever approved its results, and the lab head's signature is stamped
    on the PDF they reviewed once they sign."""

    def prepared(self):
        self.run_preparation()
        report = self.report()
        return report, report._candidate()

    def draft_docx(self, report):
        return self.docx_of(report.draft_file_id.current_version_id)

    def text_of(self, pdf, page=0):
        return PdfFileReader(io.BytesIO(pdf)).pages[page].extract_text()

    def test_the_draft_prints_the_signature_image_of_each_result_approver(self):
        report, _candidate = self.prepared()

        with zipfile.ZipFile(io.BytesIO(self.draft_docx(report))) as docx:
            media = [name for name in docx.namelist() if name.startswith("word/media/rIdMediLabSignature")]
            body = docx.read("word/document.xml").decode()
            relationships = docx.read("word/_rels/document.xml.rels").decode()
            images = [docx.read(name) for name in media]
        self.assertTrue(media)
        self.assertEqual(set(images), {SIGNATURE_PNG})
        self.assertIn("<w:drawing ", body)
        self.assertIn("rIdMediLabSignature", relationships)
        self.assertIn(report._signature_box_marker(), body)

    def test_preparing_records_the_box_of_the_report_signatures(self):
        _report, candidate = self.prepared()

        box = assert_instance(candidate.signature_box, str)
        left, bottom, right, top = (float(value) for value in box.split(","))
        width, height = box_size()
        self.assertAlmostEqual(right - left, width, places=1)
        self.assertAlmostEqual(top - bottom, height, places=1)
        self.assertEqual(candidate.signature_box_page, 0)

    def test_a_pdf_without_the_box_is_not_prepared(self):
        self.conversion.side_effect = lambda url, sha256, title: report_pdf()

        with self.assertRaisesRegex(UserError, "box for the report's signatures"):
            self.prepare()

    def test_signing_stamps_the_lab_head_in_the_box_and_issues_the_stamped_pdf(self):
        report, candidate = self.prepared()

        self.sign(report)

        stamped = bytes(candidate.stamped_attachment_id.raw)
        self.assertEqual(bytes(report.attachment_id.raw), stamped)
        self.assertIn(self.lab_head.name, self.text_of(stamped))
        self.assertIn("Lab head", self.text_of(stamped))
        self.assertNotIn(self.lab_head.name, self.text_of(bytes(candidate.attachment_id.raw)))

    def test_the_stamp_keeps_the_reviewed_pdf_as_it_was(self):
        report, candidate = self.prepared()
        reviewed = bytes(candidate.attachment_id.raw)

        self.sign(report)

        self.assertEqual(bytes(candidate.attachment_id.raw), reviewed)
        self.assertIn("prepared report", self.text_of(bytes(candidate.stamped_attachment_id.raw)))

    def test_a_lab_head_without_a_signature_image_cannot_sign_the_report(self):
        report, candidate = self.prepared()
        self.lab_head._signing_remove_image()

        with self.assertRaisesRegex(UserError, "My Signature"):
            self.as_person(report, self.lab_head).action_request_sign()
        self.assertFalse(candidate.stamped_attachment_id)
        self.assertNotEqual(report.status, "issued")
