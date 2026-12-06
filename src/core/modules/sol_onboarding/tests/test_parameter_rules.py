from odoo.tests import BaseCase, tagged

from odoo.addons.sol_onboarding.services.parameter_rules import ParameterName, suggest, suggest_parameters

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

    def test_the_technique_a_test_name_ends_with_is_left_out(self):
        # Rows of VILAS 605's list of accredited tests, as its PDF gives them.
        rows = (
            (
                "Định lượng Coliforms Phương pháp sử dụng đĩa đếm Petrifilm",
                "Enumeration of Coliforms Petrifilm count plate method",
                ("Coliforms", "Coliforms"),
            ),
            (
                "Định lượng Coliforms. Phương pháp sử dụng đĩa đếm Compact Dry",
                "Enumeration of Coliforms Compact Dry count plate method",
                ("Coliforms", "Coliforms"),
            ),
            (
                "Định lượng Coliforms Phương pháp lọc màng",
                "Enumeration of Coliforms Membrane filtration method",
                ("Coliforms", "Coliforms"),
            ),
            (
                "Định lượng Enterobacteriaceae Phương pháp sử dụng đĩa đếm Petrifilm",
                "Enumeration of Enterobacteriaceae. Petrifilm count plate method",
                ("Enterobacteriaceae", "Enterobacteriaceae"),
            ),
            (
                "Định lượng tổng vi khuẩn hiếu khí Phương pháp sử dụng đĩa đếm Petrifilm",
                "Enumeration of aerobic plate count Petrifilm count plate method.",
                ("Aerobic plate count", "Tổng vi khuẩn hiếu khí"),
            ),
            (
                "Định lượng tổng số vi sinh vật Kỹ thuật đếm khuẩn lạc ở 30OC.",
                "Enumeration of microorganisms Colony count technique at 300C.",
                ("Microorganisms", "Tổng số vi sinh vật"),
            ),
            (
                "Định lượng Bacillus cereus giả định Kỹ thuật đếm khuẩn lạc ở 300C",
                "Enumeration of presumptive Bacillus cereus Colony-count technique at 300C",
                ("Presumptive Bacillus cereus", "Bacillus cereus giả định"),
            ),
            (
                "Định lượng Vibrio parahaemolyticus Kỹ thuật đếm số có xác suất lớn nhất",
                "Enumeration of Vibrio parahaemolyticus Most probable number technique",
                ("Vibrio parahaemolyticus", "Vibrio parahaemolyticus"),
            ),
            (
                "Định lượng bào tử vi khuẩn kỵ khí khử sulfit (Clostridia) Phương pháp lọc màng",
                "Enumeration of the spores of Sulfite - reducing anaerobes (Clostridia) Membrane filtration method",
                (
                    "Spores of Sulfite - reducing anaerobes (Clostridia)",
                    "Bào tử vi khuẩn kỵ khí khử sulfit (Clostridia)",
                ),
            ),
            (
                "Xác định độ ẩm Phương pháp trọng lượng",
                "Determination of Moisture content Gravimetric method",
                ("Moisture", "Độ ẩm"),
            ),
            (
                "Xác định hàm lượng NaCl Phương pháp chuẩn độ",
                "Determination of NaCl content Volumetric Method",
                ("NaCl", "NaCl"),
            ),
            (
                "Xác định hàm lượng Nitrit Phương pháp UV-VIS",
                "Determination of Nitrite content UV-VIS method",
                ("Nitrite", "Nitrit"),
            ),
            ("Phát hiện Salmonella spp.", "Detection of Salmonella spp.", ("Salmonella spp.", "Salmonella spp.")),
        )
        for test_vi, test_en, (name_en, name_vi) in rows:
            with self.subTest(test_en):
                self.assertEqual(suggest_parameters(test_vi, test_en, ""), [ParameterName(name_en, name_vi)])

    def test_the_technique_is_left_out_before_the_names_are_split(self):
        self.assertEqual(
            suggest_parameters(
                "Định lượng nấm men và nấm mốc Kỹ thuật đếm khuẩn lạc trong các sản phẩm có hoạt độ nước nhỏ hơn hoặc "
                "bằng 0,95",
                "Enumeration of yeasts and moulds Colony count technique in products with water activity less than or "
                "equal to 0,95",
                "",
            ),
            [ParameterName("Yeasts", "Nấm men"), ParameterName("Moulds", "Nấm mốc")],
        )
        self.assertEqual(
            suggest_parameters(
                "Định lượng nhanh nấm men và nấm mốc sử dụng thạch Symphony",
                "Enumeration of yeasts and molds using Symphony agar",
                "",
            ),
            [ParameterName("Yeasts", "Nấm men"), ParameterName("Molds", "Nấm mốc")],
        )

    def test_a_technique_inside_brackets_stays(self):
        self.assertEqual(
            suggest_parameters("", "Determination of Viscosity index (calculated by ASTM D2270 method)", ""),
            [
                ParameterName(
                    "Viscosity index (calculated by ASTM D2270 method)",
                    "Viscosity index (calculated by ASTM D2270 method)",
                )
            ],
        )

    def test_labels_without_semicolons_name_the_parameters(self):
        self.assertEqual(
            suggest_parameters(
                "Xác định kim loại", "Determination of metals", "Zn: 15 mg/kg Cu: 12 mg/kg Fe: 15 mg/kg"
            ),
            [ParameterName("Zn", "Zn"), ParameterName("Cu", "Cu"), ParameterName("Fe", "Fe")],
        )

    def test_a_bilingual_label_gives_both_names(self):
        self.assertEqual(
            suggest_parameters("", "", "Benzen/benzene: 0,1 %wt P/M xylen/p/m- xylene: 0,5 %wt")[:2],
            [ParameterName("Benzene", "Benzen"), ParameterName("p/m- xylene", "P/M xylen")],
        )

    def test_labels_of_a_detection_limit_name_sample_types_not_parameters(self):
        self.assertEqual(
            suggest_parameters(
                "Định lượng E. coli",
                "Enumeration of E. coli",
                "eLOD50 CFU/100 mL: Nước sạch/domestic water: 1,4 Nước mặt/ surface water: 1,0",
            ),
            [ParameterName("E. coli", "E. coli")],
        )

    def test_test_methods_of_is_left_out(self):
        self.assertEqual(
            suggest_parameters("Phương pháp thử tính bảo vệ", "Test methods of protective property", "")[0].name_en,
            "Protective property",
        )

    def test_a_trailing_condition_is_left_out(self):
        self.assertEqual(
            suggest_parameters(
                "Xác định thành phần chưng cất ở áp suất khí quyển",
                "Determination of distillation composition at Atmospheric Pressure",
                "Tới/to: 400 oC",
            ),
            [ParameterName("Distillation composition", "Thành phần chưng cất")],
        )

    def test_the_note_says_what_the_rules_did(self):
        self.assertEqual(
            suggest("Xác định độ axit và trị số axit", "Determination of acidity and acid number", "").note,
            'Dropped "Determination of"; split at "and"',
        )
        self.assertEqual(suggest("", "", "Mg: 0,20 mg/L Ca: 0,20 mg/L").note, "Labels of the limit")
        self.assertEqual(suggest("", "Boiling point", "").note, "")
