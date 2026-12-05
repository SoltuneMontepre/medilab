from io import BytesIO
from unittest.mock import patch

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from odoo.tests import BaseCase, tagged
from odoo.tools import file_open

from odoo.addons.sol_onboarding.services import scope_table
from odoo.addons.sol_onboarding.services.scope_table import read_scope_rows

BORDERS = (60, 100, 220, 400, 470, 560)
HEADING = ("No.", "Materials", "The Name of specific tests", "Limit", "Test methods")


def _read(path: str) -> bytes:
    with file_open(f"sol_onboarding/tests/pages/{path}", "rb") as pdf:
        return pdf.read()


# A bordered list in English, one page per (field heading or None, rows), each page's table under its own heading row.
# The pages after the first hold that many more drawn lines.
def _list_pdf(pages, extra_lines=0) -> bytes:
    out = BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    for index, (field, rows) in enumerate(pages):
        for step in range(extra_lines if index else 0):
            pdf.line(20, 20 + step % 400, 40, 20 + step % 400)
        if field:
            pdf.drawString(BORDERS[0], 780, f"Field of testing: {field}")
        top = 760
        for cells in (HEADING, *rows):
            bottom = top - 30
            for y in (top, bottom):
                pdf.line(BORDERS[0], y, BORDERS[-1], y)
            for x in BORDERS:
                pdf.line(x, top, x, bottom)
            for x, text in zip(BORDERS, cells, strict=False):
                pdf.drawString(x + 4, bottom + 10, text)
            top = bottom
        pdf.showPage()
    pdf.save()
    return out.getvalue()


@tagged("post_install", "-at_install")
class TestScopeTable(BaseCase):
    # VILAS 001's list: its first page, then the pages holding rows 16 to 22 and 23 to 32.
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = {row.number: row for row in read_scope_rows(_read("boa/annex-table.pdf"))}

    def test_every_numbered_row_is_read(self):
        self.assertEqual(list(self.rows), list(range(16, 33)))

    def test_rows_are_read_cell_by_cell(self):
        row = self.rows[19]
        self.assertEqual(row.material_vi, "Nhiên liệu tuốc bin hàng không, xăng hàng không")
        self.assertEqual(row.material_en, "Aviation turbine fuel, aviation gasoline")
        self.assertEqual(row.test_vi, "Xác định nhiệt độ kết tinh")
        self.assertEqual(row.test_en, "Determination of freezing point")
        self.assertEqual(row.limit, "Tới/to: -70 oC")
        self.assertIn("GOST 5066", row.methods)
        self.assertIn("ASTM D2386", row.methods)
        self.assertEqual((row.field_vi, row.field_en), ("Hóa", "Chemical"))

    def test_a_row_without_material_keeps_the_one_above(self):
        self.assertEqual(self.rows[20].material_en, "Gasoline, diesel, aviation turbine fuel")
        self.assertEqual(
            (self.rows[21].material_vi, self.rows[21].material_en),
            (self.rows[20].material_vi, self.rows[20].material_en),
        )

    def test_a_material_cell_on_a_new_page_is_read_for_all_its_rows(self):
        # Row 23 opens the third page; its material cell spans rows 23 to 28 and its text sits beside row 25.
        self.assertEqual(self.rows[22].material_en, "Gasoline, aviation turbine fuel")
        for number in range(23, 29):
            with self.subTest(number=number):
                self.assertEqual(
                    (self.rows[number].material_vi, self.rows[number].material_en), ("Dầu nhờn", "Lubricant")
                )

    def test_a_line_in_lower_case_continues_the_vietnamese_text(self):
        self.assertEqual(self.rows[22].test_vi, "Xác định các loại hydrocacbon Phương pháp hấp thụ chỉ thị huỳnh quang")
        self.assertEqual(
            self.rows[22].test_en, "Determination of Hydrocarbon Types Fluorescent Indicator Adsorption method"
        )

    def test_an_english_test_name_starts_the_english_text(self):
        self.assertEqual(self.rows[18].test_vi, "Xác định hàm lượng lưu huỳnh Mercaptan")
        self.assertEqual(self.rows[18].test_en, "Determination of Sulfur Mercaptan content")

    def test_a_limit_per_analyte_is_kept_whole(self):
        self.assertEqual(
            self.rows[22].limit, "Aromatics: (5 ~ 99) % vol; Olefins: (0,3 ~ 55) % vol; Saturates: (1 ~ 95) % vol;"
        )

    def test_a_range_keeps_its_sign(self):
        self.assertEqual(self.rows[31].limit, "0 ~ 8,0")

    def test_material_continues_across_a_page_break(self):
        rows = read_scope_rows(
            _list_pdf(
                [
                    ("Chemical", [("1.", "Water", "Determination of pH", "", "ISO 10523")]),
                    (None, [("2.", "", "Determination of nitrate", "", "ISO 7890-3")]),
                ]
            )
        )
        self.assertEqual(
            [(row.number, row.material_en, row.field_en) for row in rows],
            [
                (1, "Water", "Chemical"),
                (2, "Water", "Chemical"),
            ],
        )

    def test_a_field_heading_ends_the_material(self):
        rows = read_scope_rows(
            _list_pdf(
                [
                    ("Chemical", [("1.", "Water", "Determination of pH", "", "ISO 10523")]),
                    ("Biological", [("2.", "", "Enumeration of coliforms", "", "ISO 9308-1")]),
                ]
            )
        )
        self.assertEqual(
            [(row.number, row.material_en, row.field_en) for row in rows],
            [
                (1, "Water", "Chemical"),
                (2, "", "Biological"),
            ],
        )

    def test_no_table_gives_no_rows(self):
        for body in (_read("boa/decision.pdf"), _read("scanned.pdf"), b"not a pdf"):
            with self.subTest(body=body[:20]):
                self.assertEqual(read_scope_rows(body), [])

    def test_pages_past_the_page_cap_are_not_read(self):
        body = _list_pdf(
            [
                ("Chemical", [("1.", "Water", "Determination of pH", "", "ISO 10523")]),
                (None, [("2.", "", "Determination of nitrate", "", "ISO 7890-3")]),
            ]
        )
        self.assertEqual([row.number for row in read_scope_rows(body)], [1, 2])

        with patch.object(scope_table, "MAX_PAGES", 1):
            self.assertEqual([row.number for row in read_scope_rows(body)], [1])

    def test_a_page_with_too_many_layout_objects_is_skipped(self):
        body = _list_pdf(
            [
                ("Chemical", [("1.", "Water", "Determination of pH", "", "ISO 10523")]),
                (None, [("2.", "", "Determination of nitrate", "", "ISO 7890-3")]),
                (None, [("3.", "", "Determination of nitrite", "", "ISO 6777")]),
            ],
            extra_lines=300,
        )

        with patch.object(scope_table, "MAX_PAGE_OBJECTS", 200):
            self.assertEqual([row.number for row in read_scope_rows(body)], [1])
