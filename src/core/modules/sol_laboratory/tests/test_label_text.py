from odoo.tests import BaseCase, tagged

from odoo.addons.sol_laboratory.services.label_text import fit_lines, text_width

# The width in em of a department's line on a portion's label.
LINE = 9.5


@tagged("post_install", "-at_install")
class TestLabelText(BaseCase):
    """A text on the few lines of a label: broken at spaces and after hyphens, and shortened with "…" when longer."""

    def test_a_text_that_fits_keeps_every_word_on_its_lines(self):
        self.assertEqual(fit_lines("Microbiology laboratory", 7.0, 2), ["Microbiology", "laboratory"])
        self.assertEqual(fit_lines("Phòng Vi sinh", LINE, 2), ["Phòng Vi sinh"])
        self.assertEqual(fit_lines("", LINE, 2), [])

    def test_a_longer_text_ends_with_the_last_whole_word_that_fits_and_an_ellipsis(self):
        self.assertEqual(
            fit_lines("Pesticide residues and heavy metals analysis", LINE, 2),
            ["Pesticide residues", "and heavy metals…"],
        )
        self.assertEqual(
            fit_lines("Phòng phân tích dư lượng thuốc bảo vệ thực vật và kim loại nặng", LINE, 2),
            ["Phòng phân tích dư", "lượng thuốc bảo…"],
        )

    def test_vietnamese_letters_the_type_lacks_are_measured_in_the_wider_fallback_type(self):
        self.assertAlmostEqual(text_width("Dư lượng thuốc bảo vệ"), 10.39, places=2)
        self.assertGreater(text_width("Ư"), text_width("U"))

    def test_a_word_alone_wider_than_a_line_is_cut_with_an_ellipsis(self):
        word = "Pneumonoultramicroscopicsilicovolcanoconiosis"

        self.assertEqual(fit_lines(word, LINE, 2), ["Pneumonoultramic…"])
        self.assertEqual(fit_lines(f"Lab {word} analysis", LINE, 2), ["Lab", "Pneumonoultramic…"])
        self.assertLessEqual(text_width("Pneumonoultramic…"), LINE)

    def test_a_last_word_that_does_not_fit_with_the_ellipsis_ends_the_line_before_it(self):
        # "microbiology…" is wider than the line, so "Water" ends with the ellipsis.
        self.assertEqual(fit_lines("Water microbiology analysis", 6.5, 2), ["Water…"])
        # A single word that does not fit with the ellipsis is cut.
        self.assertEqual(fit_lines("Microbiology laboratory", 6.5, 1), ["Microbiolog…"])

    def test_a_line_breaks_after_a_hyphen_and_keeps_it(self):
        self.assertEqual(fit_lines("Water physico-chemical analysis", LINE, 2), ["Water physico-", "chemical analysis"])
        self.assertEqual(fit_lines("Water physico-chemical analysis", 7.0, 2), ["Water physico-", "chemical…"])
        self.assertEqual(fit_lines("Water physico-chemical analysis", LINE, 1), ["Water physico…"])
        self.assertEqual(
            fit_lines("Physicochemical-microbiological analysis", LINE, 2),
            ["Physicochemical-", "microbiological…"],
        )
