from odoo.tests import BaseCase, tagged

from odoo.addons.sol_laboratory.constants.result_files import DECIMAL_COMMA, DECIMAL_POINT
from odoo.addons.sol_laboratory.services.result_file import Cell, cells, decode, normal_code, normal_name, number


@tagged("post_install", "-at_install")
class TestResultFileReading(BaseCase):
    """A machine's table is read by column names without diacritics and by lab codes without punctuation."""

    def test_column_names_ignore_diacritics_case_and_punctuation(self):
        self.assertEqual(normal_name("Nồng độ (ppb)"), "nong_do_ppb")
        self.assertEqual(normal_name(" nong_do_ppb "), "nong_do_ppb")
        self.assertEqual(normal_name("Mẫu"), normal_name("MAU"))

    def test_lab_codes_compare_by_letters_and_digits(self):
        self.assertEqual(normal_code("PTN.26.11.0006"), normal_code(" ptn-26-11-0006 "))
        self.assertNotEqual(normal_code("PTN.26.11.0006"), normal_code("PTN.26.11.0060"))

    def test_numbers_follow_the_decimal_separator(self):
        self.assertEqual(number("3.02", DECIMAL_POINT), (3.02, 2))
        self.assertEqual(number("3,02", DECIMAL_COMMA), (3.02, 2))
        self.assertEqual(number("1.234,5", DECIMAL_COMMA), (1234.5, 1))
        self.assertEqual(number("-0", DECIMAL_POINT), (-0.0, 0))
        self.assertIsNone(number("<0.05", DECIMAL_POINT))
        self.assertIsNone(number("ND", DECIMAL_POINT))
        self.assertIsNone(number("", DECIMAL_POINT))

    def test_cells_of_the_sample_rows(self):
        text = "mau;dien_tich;nong_do_ppb\nPTN.26.11.0006;918;3,02\nPTN.26.11.0007;100;0,5\nPTN-26-11-0006;920;3,1\n"
        self.assertEqual(
            cells(text, ";", "Mẫu", "Nồng độ ppb", "PTN.26.11.0006"),
            [Cell(2, "3,02"), Cell(4, "3,1")],
        )
        self.assertEqual(cells(text, ";", "mau", "nong_do_ppb", "PTN.26.11.0099"), [])

    def test_a_missing_column_is_named(self):
        with self.assertRaises(KeyError) as caught:
            cells("mau,dien_tich\nPTN.26.11.0006,918\n", ",", "mau", "nong_do_ppb", "PTN.26.11.0006")
        self.assertEqual(caught.exception.args[0], "nong_do_ppb")

    def test_text_in_utf8_or_the_vietnamese_windows_encoding(self):
        self.assertEqual(decode("﻿Mẫu,3".encode()), "Mẫu,3")
        self.assertEqual(decode("Đơn vi,3".encode("cp1258")), "Đơn vi,3")
