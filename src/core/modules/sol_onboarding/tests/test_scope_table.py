from odoo.tests import BaseCase, tagged
from odoo.tools import file_open

from odoo.addons.sol_onboarding.services.scope_table import read_scope_rows


def _read(path: str) -> bytes:
    with file_open(f"sol_onboarding/tests/pages/{path}", "rb") as pdf:
        return pdf.read()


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

    def test_a_limit_per_analyte_is_kept_whole(self):
        for analyte in ("Aromatics", "Olefins", "Saturates"):
            with self.subTest(analyte=analyte):
                self.assertIn(analyte, self.rows[22].limit)

    def test_no_table_gives_no_rows(self):
        for body in (_read("boa/decision.pdf"), _read("scanned.pdf"), b"not a pdf"):
            with self.subTest(body=body[:20]):
                self.assertEqual(read_scope_rows(body), [])
