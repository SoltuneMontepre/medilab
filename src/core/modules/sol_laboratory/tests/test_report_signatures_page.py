import io
import zipfile

from lxml import etree, html

from odoo.tests import tagged
from odoo.tools.pdf import PdfFileReader

from .report_case import BUCKET_ADDRESS
from .report_pdfs import docx_marker, signing_pdf
from .report_preparation_case import ReportPreparationCase
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT
from odoo.addons.sol_laboratory.constants.report_templates import CANDIDATE_PRINT_CONTEXT
from odoo.addons.sol_laboratory.constants.signing import UNSIGNED_PRINT_CONTEXT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_stamp import MARKER_PREFIX, START_MARKER
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
PAGE_BREAK = "<w:pageBreakBefore/>"


@tagged("post_install", "-at_install")
class TestReportSignaturesPage(ReportPreparationCase):
    """The box of the report's signatures prints on the page of the approvers, never on a page of its own."""

    def body(self, docx):
        with zipfile.ZipFile(io.BytesIO(docx)) as archive:
            return archive.read("word/document.xml").decode()

    @staticmethod
    def binding(element):
        tag = element.find("w:sdtPr/w:tag", NS)
        return tag.get(f"{{{W}}}val") if tag is not None else None

    def converted(self, url):
        return self.bucket.objects[url.removeprefix(BUCKET_ADDRESS)]

    def convert_pages(self, split, together):
        """ONLYOFFICE prints the signatures as split gives their (start page, box page, marker baseline), and as
        together gives them once the document starts them on a new page."""

        def convert(url, _sha256, _title):
            docx = self.converted(url)
            start, box, baseline = together if PAGE_BREAK in self.body(docx) else split
            return signing_pdf(docx_marker(docx), start, box, baseline)

        # The preview of the template's version was converted already.
        self.conversion.reset_mock()
        self.conversion.side_effect = convert

    def prepared(self):
        self.run_preparation()
        report = self.report()
        return report, report._candidate()

    def text_of(self, pdf, page):
        return PdfFileReader(io.BytesIO(pdf)).pages[page].extract_text()

    def test_the_draft_marks_where_the_approvers_and_the_box_start_and_keeps_their_lines_together(self):
        report = self.report()
        report._generate_draft()

        docx = self.docx_of(report.draft_file_id.current_version_id)
        body = assert_instance(etree.fromstring(self.body(docx).encode()).find("w:body", NS), etree._Element)
        elements = list(body)
        texts = ["".join(node.text or "" for node in element.iter(f"{{{W}}}t")) for element in elements]
        bindings = [self.binding(element) for element in elements]
        start = texts.index(START_MARKER)
        approvers = bindings.index("medilab:approvers")
        box = bindings.index("medilab:report_signatures")
        # Only the approvers' heading stands between the marker and the approvers.
        self.assertEqual(approvers - start, 2)
        self.assertLess(approvers, box)
        lines = [element for element in elements[start:box] if element.tag == f"{{{W}}}p"]
        for line in lines:
            self.assertIsNotNone(line.find("w:pPr/w:keepNext", NS), etree.tostring(line))
        self.assertEqual(texts.count(START_MARKER), 1)
        self.assertNotIn(START_MARKER, "".join(report_docx.bindings(docx)["approvers"]))

    def test_a_box_on_the_page_after_the_approvers_moves_them_to_that_page_together(self):
        self.convert_pages(split=(0, 1, 700), together=(1, 1, 500))

        report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 2)
        self.assertIn(PAGE_BREAK, self.body(self.docx_of(candidate.docx_version_id)))
        self.assertEqual(candidate.docx_version_id, report.draft_file_id.current_version_id)
        self.assertEqual(candidate.signature_box_page, 1)
        self.assertTrue(candidate._is_current())
        pdf = bytes(candidate.attachment_id.raw)
        self.assertNotIn(START_MARKER, self.text_of(pdf, 0) + self.text_of(pdf, 1))
        self.assertIn(MARKER_PREFIX, self.text_of(pdf, 1))

    def test_a_box_drawn_into_the_bottom_margin_moves_to_the_next_page_with_the_approvers(self):
        # The box is 4 cm high, so one whose marker is 3 cm above the page's bottom ends under the page.
        self.convert_pages(split=(0, 0, 85), together=(1, 1, 500))

        _report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 2)
        self.assertIn(PAGE_BREAK, self.body(self.docx_of(candidate.docx_version_id)))
        self.assertEqual(candidate.signature_box_page, 1)

    def test_approvers_and_box_on_one_page_are_converted_once_as_they_are(self):
        self.convert_pages(split=(0, 0, 400), together=(1, 1, 500))

        _report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 1)
        self.assertNotIn(PAGE_BREAK, self.body(self.docx_of(candidate.docx_version_id)))
        self.assertEqual(candidate.signature_box_page, 0)
        self.assertNotIn(START_MARKER, self.text_of(bytes(candidate.attachment_id.raw), 0))

    def test_the_signatures_are_stamped_in_the_box_on_the_page_the_approvers_moved_to(self):
        self.convert_pages(split=(0, 1, 700), together=(1, 1, 500))
        report, candidate = self.prepared()

        self.sign(report)

        stamped = bytes(candidate.stamped_attachment_id.raw)
        self.assertIn(self.lab_head.name, self.text_of(stamped, 1))
        self.assertNotIn(self.lab_head.name, self.text_of(stamped, 0))
        self.assertNotIn(MARKER_PREFIX, self.text_of(stamped, 1))

    def test_the_built_in_report_keeps_the_approvers_and_the_box_in_one_block_that_never_splits(self):
        self.run_preparation()
        report = self.report()

        rendered, _format = (
            self.env[MODEL_IR_ACTIONS_REPORT]
            .sudo()
            .with_context(**{UNSIGNED_PRINT_CONTEXT: True, CANDIDATE_PRINT_CONTEXT: True})
            ._render_qweb_html(TEST_REPORT_REPORT, report.ids)
        )

        block = assert_instance(html.fromstring(rendered), html.HtmlElement).find_class("medilab_signing")
        self.assertEqual(len(block), 1)
        self.assertTrue(block[0].find_class("medilab_signatures"))
        self.assertIn(report._signature_box_marker(), block[0].text_content())
        self.assertRegex(rendered.decode(), r"\.medilab_signing \{ page-break-inside: avoid; \}")
