from odoo.tests import BaseCase, tagged

from odoo.addons.sol_onboarding.services.scope_limit import LimitSegment, read_limit, unit_key


def kind_value_unit(text):
    segment = read_limit(text)[0]
    return segment.kind, segment.value, segment.unit


@tagged("post_install", "-at_install")
class TestScopeLimit(BaseCase):
    def test_a_single_value_is_a_loq(self):
        self.assertEqual(read_limit("0,60 mg/kg"), [LimitSegment("", "", "loq", 0.6, "mg/kg", False)])
        self.assertEqual(kind_value_unit("≥ 0,05 %"), ("loq", 0.05, "%"))

    def test_a_name_with_numbers_is_not_a_value(self):
        segments = read_limit("1,1,1-Trichloroethane: 0,2 µg/L (1,2,3-Trichloropropane): 0,01 mg/kg")
        self.assertEqual(
            [(s.label_en, s.value, s.unit) for s in segments],
            [("1,1,1-Trichloroethane", 0.2, "µg/L"), ("(1,2,3-Trichloropropane)", 0.01, "mg/kg")],
        )

    def test_a_number_that_cannot_be_read_is_left_out(self):
        self.assertEqual(read_limit("Benzen: 1.000.5 mg/L"), [])
        self.assertEqual(read_limit("eLOD50: 1.000.5 CFU/25g"), [])
        self.assertEqual(read_limit("eLOD50: 1,3"), [])

    def test_each_compound_applies_to_every_parameter(self):
        self.assertTrue(read_limit("30 µg/kg Mỗi chất/Each compound")[0].each)
        self.assertTrue(read_limit("15 mg/kg Mỗi nguyên tố/ Each element")[0].each)
        self.assertFalse(read_limit("30 µg/kg")[0].each)

    def test_elod_and_pod_are_lods(self):
        self.assertEqual(kind_value_unit("eLOD50: 1.3 CFU/25g"), ("lod", 1.3, "CFU/25g"))
        self.assertEqual(kind_value_unit("POD95%: 5 mg/kg"), ("lod", 5.0, "mg/kg"))

    def test_a_range_gives_its_unit_only(self):
        self.assertEqual(kind_value_unit("(0,2 ~ 300.000) cSt"), ("range", None, "cSt"))
        self.assertEqual(kind_value_unit("(0,005 ÷ 25) %wt"), ("range", None, "%wt"))
        self.assertEqual(kind_value_unit("(0.5~6)g/100g"), ("range", None, "g/100g"))
        self.assertEqual(kind_value_unit("(2 ~ 12)"), ("range", None, ""))

    def test_a_bound_gives_its_unit_only(self):
        self.assertEqual(kind_value_unit("Tới/to: 400 oC"), ("bound", None, "oC"))
        self.assertEqual(kind_value_unit("Đến/to: - 30 oC"), ("bound", None, "oC"))
        self.assertEqual(kind_value_unit("≤ 288 0C"), ("bound", None, "0C"))

    def test_labels_give_one_segment_each(self):
        segments = read_limit("Mg: 0,20 mg/L Ca: 0,20 mg/L")
        self.assertEqual([(s.label_en, s.value, s.unit) for s in segments], [("Mg", 0.2, "mg/L"), ("Ca", 0.2, "mg/L")])
        segments = read_limit("Benzen/benzene: 0,1 %wt Toluen/toluene: 0,5 %wt")
        self.assertEqual(
            [(s.label_vi, s.label_en, s.value) for s in segments],
            [("Benzen", "benzene", 0.1), ("Toluen", "toluene", 0.5)],
        )

    def test_a_sample_type_label_names_its_segment(self):
        segment = read_limit("Nước sạch/ Domestic water 0,30 mg/L")[0]
        self.assertEqual((segment.label_vi, segment.label_en, segment.value), ("Nước sạch", "Domestic water", 0.3))

    def test_a_comma_decimal_and_dot_thousands(self):
        self.assertEqual(read_limit("0,0003 %")[0].value, 0.0003)
        self.assertEqual(read_limit("1.500,5 mg/kg")[0].value, 1500.5)
        self.assertEqual(read_limit("0.13%")[0].value, 0.13)

    def test_nothing_usable_gives_no_segment(self):
        for text in ("-", "1a ~ 4b", "Xem Phụ lục 1/ See Appendix 1", ""):
            with self.subTest(text):
                self.assertEqual(read_limit(text), [])

    def test_unit_keys(self):
        self.assertEqual(unit_key("oC"), unit_key("°C"))
        self.assertEqual(unit_key("0C"), unit_key("°C"))
        self.assertEqual(unit_key("%wt"), unit_key("%"))
        self.assertEqual(unit_key("mg/100 g"), unit_key("mg/100g"))
        self.assertEqual(unit_key("ug/kg"), unit_key("µg/kg"))
        self.assertNotEqual(unit_key("% vol"), unit_key("%"))
