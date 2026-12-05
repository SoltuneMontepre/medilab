from odoo.tests import BaseCase, tagged

from odoo.addons.sol_onboarding.services.parameter_rules import ParameterName, suggest_parameters

LABELLED = "Aromatics: (5 {sign} 99) % vol; Olefins: (0,3 {sign} 55) % vol; Saturates: (1 {sign} 95) % vol;"


@tagged("post_install", "-at_install")
class TestParameterRules(BaseCase):
    def test_a_verb_phrase_and_content_are_left_out(self):
        self.assertEqual(
            suggest_parameters(
                "Xác định hàm lượng lưu huỳnh Mercaptan",
                "Determination of Sulfur Mercaptan content",
                "(0,0003 ÷ 0,01) %wt",
            ),
            [ParameterName("Sulfur Mercaptan", "Lưu huỳnh Mercaptan")],
        )

    def test_one_label_in_a_limit_does_not_name_a_parameter(self):
        self.assertEqual(
            suggest_parameters("Xác định nhiệt độ kết tinh", "Determination of freezing point", "Tới/to: -70 oC"),
            [ParameterName("Freezing point", "Nhiệt độ kết tinh")],
        )

    def test_two_names_of_the_same_count_in_both_languages_are_two_parameters(self):
        self.assertEqual(
            suggest_parameters(
                "Xác định chỉ số iod và hàm lượng Hydrocacbon chưa no",
                "Determination of iodine index and unsaturated hydrocarbon content",
                "",
            ),
            [
                ParameterName("Iodine index", "Chỉ số iod"),
                ParameterName("Unsaturated hydrocarbon", "Hydrocacbon chưa no"),
            ],
        )

    def test_names_of_different_counts_stay_one_parameter(self):
        self.assertEqual(
            suggest_parameters("Xác định độ nhớt", "Determination of viscosity and density", ""),
            [ParameterName("Viscosity and density", "Độ nhớt")],
        )

    def test_a_name_in_brackets_is_not_split(self):
        self.assertEqual(
            suggest_parameters(
                "Xác định Chỉ số độ nhớt (tính toán từ độ nhớt ở 40 oC và 100 oC)",
                "Determination of Viscosity index (calculated from viscosity at 40 oC and 100 oC)",
                "",
            ),
            [
                ParameterName(
                    "Viscosity index (calculated from viscosity at 40 oC and 100 oC)",
                    "Chỉ số độ nhớt (tính toán từ độ nhớt ở 40 oC và 100 oC)",
                )
            ],
        )

    def test_the_labels_of_a_limit_name_the_parameters_whatever_the_test(self):
        for sign in ("÷", "~"):
            with self.subTest(sign=sign):
                self.assertEqual(
                    suggest_parameters(
                        "Xác định các loại hydrocacbon",
                        "Determination of Hydrocarbon Types",
                        LABELLED.format(sign=sign),
                    ),
                    [ParameterName(name, name) for name in ("Aromatics", "Olefins", "Saturates")],
                )

    def test_a_name_keeps_the_case_of_a_word_that_is_not_all_lower_case(self):
        self.assertEqual(
            suggest_parameters("Xác định độ pH", "Determination of pH", ""), [ParameterName("pH", "Độ pH")]
        )
        self.assertEqual(suggest_parameters("Xác định pKa", "Determination of pKa", ""), [ParameterName("pKa", "pKa")])

    def test_testing_at_the_start_of_a_name_is_left_out_whole(self):
        self.assertEqual(
            suggest_parameters("Thử nghiệm vi sinh", "Test for microbes", ""), [ParameterName("Microbes", "Vi sinh")]
        )
        self.assertEqual(
            suggest_parameters("Thử độ cứng", "Test for hardness", ""), [ParameterName("Hardness", "Độ cứng")]
        )

    def test_nothing_gives_no_parameters(self):
        self.assertEqual(suggest_parameters("", "", ""), [])
        self.assertEqual(suggest_parameters("Xác định", "Determination of", ""), [])
