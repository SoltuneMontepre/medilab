import io
import zipfile

from lxml import etree, html

from odoo.tests import tagged
from odoo.tools.pdf import PdfFileReader

from .report_case import BUCKET_ADDRESS
from .report_pdfs import docx_marker, docx_start_marker, marked_pdf, signing_pdf
from .report_preparation_case import ReportPreparationCase
from odoo.addons.sol_laboratory.constants.laboratory_files import RETENTION_REMOVED, VERIFIED
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT, MODEL_LABORATORY_CONTENT
from odoo.addons.sol_laboratory.constants.report_templates import CANDIDATE_PRINT_CONTEXT
from odoo.addons.sol_laboratory.constants.signing import UNSIGNED_PRINT_CONTEXT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.services import report_docx, report_stamp
from odoo.addons.sol_laboratory.services.report_stamp import MARKER_PREFIX, START_MARKER_PREFIX
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
SIGNING_SECTIONS = [("block", "approvers", "Approved by"), ("block", "report_signatures", "Signed By")]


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

    @staticmethod
    def text(element):
        return "".join(node.text or "" for node in element.iter(f"{{{W}}}t"))

    def elements(self, docx):
        """The paragraphs, tables and bindings of the body, in order."""
        root = etree.fromstring(self.body(docx).encode())
        return list(assert_instance(root.find("w:body", NS), etree._Element))

    def new_page_lines(self, docx):
        """The text of each paragraph of the body that starts a new page."""
        root = etree.fromstring(self.body(docx).encode())
        return [
            self.text(line) for line in root.iter(f"{{{W}}}p") if line.find("w:pPr/w:pageBreakBefore", NS) is not None
        ]

    def filled(self, sections=SIGNING_SECTIONS, **values):
        """A document of the sections, filled with an approver, the box of the report's signatures and the values."""
        docx = report_docx.starter("Report", [], ("report_number", "No"), [], sections)
        return report_docx.fill(
            docx,
            {
                "approvers": [report_docx.signatures([("Laboratory head", "An")])],
                "report_signatures": [report_docx.signature_box(report_stamp.marker(7))],
                **values,
            },
        )

    def converted(self, url):
        return self.bucket.objects[url.removeprefix(BUCKET_ADDRESS)]

    def convert_pages(self, split, together):
        """ONLYOFFICE prints the signatures as split gives their (start page, box page, marker baseline), and as
        together gives them once the document starts them on a new page."""

        def convert(url, _sha256, _title):
            docx = self.converted(url)
            start_marker = docx_start_marker(docx)
            # Only a new page at the marked line moves the approvers and the box.
            start, box, baseline = together if self.new_page_lines(docx) == [start_marker] else split
            return signing_pdf(docx_marker(docx), start_marker, start, box, baseline)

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
        elements = self.elements(docx)
        texts = [self.text(element) for element in elements]
        bindings = [self.binding(element) for element in elements]
        marker = assert_instance(report_docx.signing_marker(docx), str)
        self.assertRegex(marker, rf"\A{START_MARKER_PREFIX}[0-9A-F]{{16}}\Z")
        start = texts.index(marker)
        approvers = bindings.index("medilab:approvers")
        box = bindings.index("medilab:report_signatures")
        # Only the approvers' heading stands between the marker and the approvers.
        self.assertEqual(approvers - start, 2)
        self.assertLess(approvers, box)
        lines = [element for element in elements[start:box] if element.tag == f"{{{W}}}p"]
        for line in lines:
            self.assertIsNotNone(line.find("w:pPr/w:keepNext", NS), etree.tostring(line))
        self.assertEqual(len([text for text in texts if START_MARKER_PREFIX in text]), 1)
        self.assertNotIn(START_MARKER_PREFIX, "".join(report_docx.bindings(docx)["approvers"]))

    def test_a_box_on_the_page_after_the_approvers_moves_them_to_that_page_together(self):
        self.convert_pages(split=(0, 1, 700), together=(1, 1, 500))

        report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 2)
        moved = self.docx_of(candidate.docx_version_id)
        self.assertEqual(self.new_page_lines(moved), [report_docx.signing_marker(moved)])
        self.assertEqual(candidate.docx_version_id, report.draft_file_id.current_version_id)
        self.assertEqual(candidate.signature_box_page, 1)
        self.assertTrue(candidate._is_current())
        pdf = bytes(candidate.attachment_id.raw)
        self.assertNotIn(START_MARKER_PREFIX, self.text_of(pdf, 0) + self.text_of(pdf, 1))
        self.assertIn(MARKER_PREFIX, self.text_of(pdf, 1))

    def test_the_document_converted_first_is_released_once_the_moved_one_is_converted(self):
        self.convert_pages(split=(0, 1, 700), together=(1, 1, 500))

        _report, candidate = self.prepared()

        first, moved = (call.args[0].removeprefix(BUCKET_ADDRESS) for call in self.conversion.call_args_list)
        contents = self.env[MODEL_LABORATORY_CONTENT].sudo()
        self.assertEqual(contents.search([("object_key", "=", first)]).state, RETENTION_REMOVED)
        kept = candidate.docx_version_id.sudo().content_id
        self.assertEqual((kept.object_key, kept.state), (moved, VERIFIED))

    def test_a_box_drawn_into_the_bottom_margin_moves_to_the_next_page_with_the_approvers(self):
        # The box is 4 cm high, so one whose marker is 3 cm above the page's bottom ends under the page.
        self.convert_pages(split=(0, 0, 85), together=(1, 1, 500))

        _report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 2)
        moved = self.docx_of(candidate.docx_version_id)
        self.assertEqual(self.new_page_lines(moved), [report_docx.signing_marker(moved)])
        self.assertEqual(candidate.signature_box_page, 1)

    def test_a_box_ending_in_the_bottom_margin_above_the_page_end_moves_too(self):
        # The bottom margin is 2 cm, 56.7 points; this box ends 18.6 points above the page's end.
        self.convert_pages(split=(0, 0, 130), together=(1, 1, 500))

        _report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 2)
        self.assertEqual(candidate.signature_box_page, 1)

    def test_a_box_ending_right_above_the_bottom_margin_stays_on_its_page(self):
        # This box ends 63.6 points above the page's end, over the 56.7 points of the bottom margin.
        self.convert_pages(split=(0, 0, 175), together=(1, 1, 500))

        _report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 1)
        self.assertEqual(self.new_page_lines(self.docx_of(candidate.docx_version_id)), [])
        self.assertEqual(candidate.signature_box_page, 0)

    def test_the_bottom_margin_is_the_one_of_the_section_printing_the_box(self):
        filled = self.filled()
        self.assertAlmostEqual(report_docx.box_bottom_margin(filled), 56.7)
        # The box's section ends in a paragraph after it, with a 1 cm margin; the section after it has one of 5 cm.
        parts = report_docx._parts(filled)
        last = assert_instance(parts[report_docx.BODY].find("w:body/w:sectPr", NS), etree._Element)
        own = etree.fromstring(etree.tostring(last))
        assert_instance(own.find("w:pgMar", NS), etree._Element).set(f"{{{W}}}bottom", "567")
        assert_instance(last.find("w:pgMar", NS), etree._Element).set(f"{{{W}}}bottom", "2835")
        ending = etree.Element(f"{{{W}}}p")
        etree.SubElement(ending, f"{{{W}}}pPr").append(own)
        last.addprevious(ending)

        self.assertAlmostEqual(report_docx.box_bottom_margin(report_docx._write(filled, parts)), 28.35)

    def test_a_binding_between_the_approvers_and_the_box_starts_the_group_at_the_heading_of_the_box(self):
        sections = [SIGNING_SECTIONS[0], ("line", "note", "Note"), SIGNING_SECTIONS[1]]

        elements = self.elements(self.filled(sections, note="Kept with the approvers"))

        texts = [self.text(element) for element in elements]
        start = next(index for index, text in enumerate(texts) if text.startswith(START_MARKER_PREFIX))
        self.assertEqual(texts[start + 1], "Signed By")
        self.assertEqual(self.binding(elements[start + 2]), "medilab:report_signatures")
        self.assertLess(texts.index("Note: Kept with the approvers"), start)
        heading = elements[texts.index("Approved by")]
        self.assertIsNone(heading.find("w:pPr/w:keepNext", NS))

    def test_a_value_that_reads_like_a_marker_is_not_taken_for_where_the_signatures_start(self):
        look_alike = f"{START_MARKER_PREFIX}{'0' * 16}"
        sections = [("block", "remarks", "Remarks"), *SIGNING_SECTIONS]

        filled = self.filled(sections, remarks=[report_docx.paragraph(look_alike)])

        marker = report_docx.signing_marker(filled)
        self.assertNotEqual(marker, look_alike)
        moved = report_docx.with_signatures_on_new_page(filled)
        self.assertEqual(self.new_page_lines(moved), [marker])
        self.assertIn(look_alike, report_docx.bindings(moved)["remarks"])

    def test_report_text_that_starts_like_the_marker_stays_in_the_pdf(self):
        marker = report_stamp.start_marker("ab" * 32)
        box = report_stamp.marker(7)
        pdf = marked_pdf([[(72, 700, START_MARKER_PREFIX)], [(72, 720, marker), (80, 300, box)]])

        self.assertEqual(report_stamp.start_page(pdf, marker), 1)
        cleaned = report_stamp.without_start_marker(pdf, marker)

        self.assertIn(START_MARKER_PREFIX, self.text_of(cleaned, 0))
        self.assertNotIn(START_MARKER_PREFIX, self.text_of(cleaned, 1))
        self.assertEqual(report_stamp.find_box(cleaned, box), report_stamp.find_box(pdf, box))

    def test_every_print_of_the_marker_is_removed_and_the_boxes_keep_theirs(self):
        marker = report_stamp.start_marker("ab" * 32)
        box = report_stamp.marker(7)
        pdf = marked_pdf([[(72, 720, marker), (80, 600, box)], [(72, 720, marker), (72, 400, marker), (80, 300, box)]])

        cleaned = report_stamp.without_start_marker(pdf, marker)

        for page in (0, 1):
            self.assertNotIn(START_MARKER_PREFIX, self.text_of(cleaned, page))
            self.assertIn(box, self.text_of(cleaned, page))

    def test_approvers_and_box_on_one_page_are_converted_once_as_they_are(self):
        self.convert_pages(split=(0, 0, 400), together=(1, 1, 500))

        _report, candidate = self.prepared()

        self.assertEqual(self.conversion.call_count, 1)
        self.assertEqual(self.new_page_lines(self.docx_of(candidate.docx_version_id)), [])
        self.assertEqual(candidate.signature_box_page, 0)
        self.assertNotIn(START_MARKER_PREFIX, self.text_of(bytes(candidate.attachment_id.raw), 0))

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
