import io
import zipfile
from unittest.mock import patch

from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools import SQL
from odoo.tools.pdf import PdfFileReader

from .report_pdfs import report_pdf
from .report_preparation_case import ReportPreparationCase
from .signing_ready import SIGNATURE_PNG
from odoo.addons.sol_laboratory.constants.laboratory_files import GENERATED
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT, MODEL_LABORATORY_CONTENT
from odoo.addons.sol_laboratory.constants.report_templates import CANDIDATE_PRINT_CONTEXT, REPORT_GENERATION_CONTEXT
from odoo.addons.sol_laboratory.constants.signing import UNSIGNED_PRINT_CONTEXT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.services import report_stamp
from odoo.addons.sol_laboratory.services.report_stamp import box_size
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

DOCUMENT_XML = "word/document.xml"
PREPARE_AGAIN = "prepare the PDF again"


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
        approver = report._print_signers(report_signers=False)[0]

        with zipfile.ZipFile(io.BytesIO(self.draft_docx(report))) as docx:
            media = [name for name in docx.namelist() if name.startswith("word/media/medilab-")]
            body = docx.read(DOCUMENT_XML).decode()
            relationships = docx.read("word/_rels/document.xml.rels").decode()
            images = [docx.read(name) for name in media]
        self.assertTrue(media)
        # The letterhead of the report's template prints the laboratory's logo besides, and its head the verification QR.
        self.assertEqual(set(images) - {report._letterhead_logo(), report._verification_qr()}, {SIGNATURE_PNG})
        self.assertIn("<w:drawing>", body)
        self.assertIn("rIdMedilab", relationships)
        self.assertIn(approver["signed_on"], body)
        self.assertIn(report._signature_box_marker(), body)
        html, _format = (
            self.env[MODEL_IR_ACTIONS_REPORT]
            .sudo()
            .with_context(**{UNSIGNED_PRINT_CONTEXT: True, CANDIDATE_PRINT_CONTEXT: True})
            ._render_qweb_html(TEST_REPORT_REPORT, report.ids)
        )
        self.assertIn(approver["signed_on"], html.decode())

    def test_preparing_records_the_box_of_the_report_signatures(self):
        _report, candidate = self.prepared()

        box = assert_instance(candidate.signature_box, str)
        left, bottom, right, top = (float(value) for value in box.split(","))
        width, height = box_size()
        self.assertAlmostEqual(right - left, width, places=1)
        self.assertAlmostEqual(top - bottom, height, places=1)
        self.assertEqual(candidate.signature_box_page, 0)

    def test_a_pdf_without_the_box_is_not_prepared(self):
        self.conversion.side_effect = lambda _url, _sha256, _title: report_pdf()

        with self.assertRaisesRegex(UserError, "box for the report's signatures"):
            self.prepare()

    def test_signing_stamps_the_lab_head_in_the_box_and_issues_the_stamped_pdf(self):
        report, candidate = self.prepared()

        self.sign(report)

        stamped = bytes(candidate.stamped_attachment_id.raw)
        self.assertEqual(bytes(report.attachment_id.raw), stamped)
        self.assertIn(self.lab_head.name, self.text_of(stamped))
        self.assertIn("Lab head", self.text_of(stamped))
        self.assertNotIn(report_stamp.MARKER_PREFIX, self.text_of(stamped))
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

    def test_a_candidate_without_a_signature_box_is_refused_until_prepared_again(self):
        report, candidate = self.prepared()
        self.env.cr.execute(
            SQL("UPDATE medilab_test_report_candidate SET signature_box = NULL WHERE id = %s", candidate.id)
        )
        candidate.invalidate_recordset(["signature_box"])

        self.assertFalse(candidate._is_current())
        with self.assertRaisesRegex(UserError, PREPARE_AGAIN):
            self.as_person(report, self.lab_head).action_request_sign()
        with self.assertRaisesRegex(UserError, PREPARE_AGAIN):
            candidate._stamp(report._report_signers())
        with self.assertRaisesRegex(UserError, PREPARE_AGAIN):
            candidate._signed_pdf()
        self.assertNotEqual(report.status, "issued")

    def test_a_draft_generated_before_the_signature_box_prepares_its_pdf(self):
        report = self.report()
        report._generate_draft()
        current = report.draft_file_id.current_version_id
        with zipfile.ZipFile(io.BytesIO(self.docx_of(current))) as archive:
            root = etree.fromstring(archive.read(DOCUMENT_XML))
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            for control in list(root.findall(".//w:sdt", ns)):
                tag = control.find("w:sdtPr/w:tag", ns)
                if tag is not None and tag.get(f"{{{ns['w']}}}val") == "medilab:report_signatures":
                    parent = control.getparent()
                    if parent is not None:
                        parent.remove(control)
            rebuilt = io.BytesIO()
            with zipfile.ZipFile(rebuilt, "w", zipfile.ZIP_DEFLATED) as target:
                for info in archive.infolist():
                    data = (
                        etree.tostring(root, xml_declaration=True, encoding="UTF-8")
                        if info.filename == DOCUMENT_XML
                        else archive.read(info)
                    )
                    target.writestr(info, data)
        old_content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(rebuilt.getvalue())
        report.draft_file_id.with_context(**{REPORT_GENERATION_CONTEXT: True})._add_version(
            content=old_content, source=GENERATED, user=self.env.user
        )

        candidate = report._prepare_candidate()

        self.assertTrue(candidate.signature_box)

    def test_a_stamping_failure_raises_a_user_error_on_signing(self):
        report, candidate = self.prepared()

        with (
            patch.object(report_stamp, "stamp", side_effect=report_stamp.ReportStampFailed("corrupt pdf")),
            self.assertRaisesRegex(UserError, "could not be stamped"),
        ):
            self.sign(report)
        self.assertFalse(candidate.stamped_attachment_id)
        self.assertNotEqual(report.status, "issued")

    def test_a_long_line_of_the_stamp_is_printed_smaller_before_it_is_cut(self):
        font = report_stamp._font()
        level = "Trưởng Phòng Thí Nghiệm / Lab head"

        text, size = report_stamp._fit(level, font, 9.0, 126.0)
        self.assertEqual(text, level)
        self.assertLess(size, 9.0)

        text, size = report_stamp._fit(level * 4, font, 9.0, 126.0)
        self.assertTrue(text.endswith("…"))
        self.assertEqual(size, report_stamp.MIN_FONT_SIZE)

    def test_a_line_that_fits_once_printed_smaller_is_never_cut(self):
        font = report_stamp._font()
        level = "Trưởng Phòng Thí Nghiệm / Lab head"
        width, _height = box_size()
        # The width beside the signature image, and the sizes of the lines of one to three signers.
        text_width = width * 0.55 - 2 * report_stamp.PADDING

        for size in (9.0, 7.946666666666668, 7.5):
            with self.subTest(size=size):
                self.assertEqual(report_stamp._fit(level, font, size, text_width)[0], level)
