from freezegun import freeze_time

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_RESULT,
    MODEL_TESTING_METHOD,
)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestResultAssessment(ResultCase):
    """The lead way of testing detects 0.002 mg/g and quantifies 0.006 mg/g on the sample's type."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.applicability.write({"lod": 0.002, "loq": 0.006})

    def narrower_type(self):
        """Move the sample to a narrower type with its own way of testing, on which the regulation sets no limit."""
        still_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Still water", "parent_id": self.sample_type.id})
        self.offer(self.parameter, still_water)
        self.sample.sample_type_id = still_water

    def test_a_result_copies_its_way_sample_type_unit_and_detection_limits(self):
        result = self.enter(value=0.0125, value_decimals=4)

        self.assertEqual(result.parameter_method_id, self.pair)
        self.assertEqual(result.sample_type_id, self.sample_type)
        self.assertEqual(result.unit_id, self.unit)
        self.assertEqual((result.lod, result.loq), (0.002, 0.006))
        self.assertEqual((result.value, result.value_decimals), (0.0125, 4))
        self.assertEqual(result.regulation_id, self.sample.regulation_id)
        self.assertTrue(result.comparison_requested)

    def test_catalog_edits_do_not_change_what_a_result_copied(self):
        result = self.enter()
        icp_ms = self.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 10912:2015", "name": "Lead by ICP-MS", "field_id": self.testing_field.id}
        )
        other = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": icp_ms.id, "department_id": self.department.id}
        )

        self.applicability.write({"lod": 0.004, "loq": 0.012, "result_decimals": 1})
        self.limit.write({"max_value": 0.05, "decimals": 1})
        self.offer(self.parameter, self.sample_type, way=other, is_default=True)
        self.env.flush_all()
        result.invalidate_recordset()

        self.assertEqual(result.parameter_method_id, self.pair)
        self.assertEqual((result.lod, result.loq, result.value_decimals), (0.002, 0.006, 3))
        self.assertEqual((result.limit_max, result.limit_decimals, result.limit_unit_id), (0.01, 0, self.unit))

    def test_a_tester_cannot_rewrite_what_a_result_copied(self):
        result = self.enter()

        for values in ({"lod": 0.1}, {"parameter_method_id": False}, {"comparison_requested": False}):
            with self.subTest(values=values), self.assertRaises(UserError):
                self.as_person(result, self.tester).write(values)

    def test_an_absent_lod_stays_absent_and_zero_stays_zero(self):
        self.applicability.write({"lod": False, "loq": 0.0})

        result = self.enter()

        self.assertIs(result.lod, False)
        self.assertEqual(result.loq, 0.0)
        self.assertIsNot(result.loq, False)

    def test_a_result_outside_the_requested_comparison_takes_no_conclusion(self):
        test = self.add_test()

        result = self.enter(test=test)

        self.assertFalse(result.comparison_requested)
        self.assertFalse(result.limit_missing)
        with self.assertRaises(ValidationError):
            self.as_person(result, self.tester).conclusion = "pass"
        self.send(result)
        self.assertEqual(result.status, "requested")

    def test_a_sample_without_a_regulation_needs_no_conclusion(self):
        self.sample.regulation_id = False

        result = self.enter()

        self.assertFalse(result.regulation_id)
        self.assertFalse(result.comparison_requested)
        self.send(result)
        self.assertEqual(result.status, "requested")

    def test_a_missing_exact_type_limit_is_assessed_only_as_insufficient_basis(self):
        self.narrower_type()

        result = self.enter(conclusion=False)

        self.assertTrue(result.comparison_requested)
        self.assertTrue(result.limit_missing)
        for conclusion in ("pass", "fail"):
            with self.subTest(conclusion=conclusion), self.assertRaises(ValidationError):
                self.as_person(result, self.tester).conclusion = conclusion
        with self.assertRaises(UserError):
            self.send(result)
        self.as_person(result, self.tester).conclusion = "insufficient"
        self.send(result)
        self.assertEqual(result.status, "requested")

    def test_a_result_not_detected_is_never_passed_by_inference(self):
        result = self.enter(value=False, result_kind="not_detected", conclusion=False)

        self.assertEqual(result.system_assessment, "review")

        self.assertFalse(result.conclusion)
        with self.assertRaises(UserError):
            self.send(result)
        self.as_person(result, self.tester).conclusion = "insufficient"
        self.send(result)
        self.assertEqual(result.conclusion, "insufficient")

    def test_the_value_suggests_the_kind_and_the_system_writes_the_text_with_the_copied_threshold(self):
        cases = (
            (0.001, "not_detected", "ND (LOD = 0.002 mg/g)", "KPH (LOD = 0,002 mg/g)"),
            (0.004, "below_loq", "< 0.006 mg/g", "< 0,006 mg/g"),
            (0.008, "measured", "0.008", "0,008"),
        )
        for value, kind, english, vietnamese in cases:
            with self.subTest(value=value):
                result = self.enter(value=value)
                self.assertEqual(result.result_kind, kind)
                self.assertEqual(result.value, value)
                self.assertEqual(result.value_display, english)
                self.assertEqual(result.with_context(lang="vi_VN").value_display, vietnamese)

    def test_without_an_lod_only_below_the_loq_is_suggested_and_not_detected_prints_nd(self):
        self.applicability.lod = False
        result = self.enter(value=0.0001)
        self.assertEqual(result.result_kind, "below_loq")

        self.as_person(result, self.tester).result_kind = "not_detected"

        self.assertEqual((result.value_display, result.with_context(lang="vi_VN").value_display), ("ND", "KPH"))

    def test_below_the_loq_is_refused_when_the_way_states_no_loq(self):
        self.applicability.loq = False
        result = self.enter(value=0.008)

        with self.assertRaisesRegex(ValidationError, "states no LOQ"):
            self.as_person(result, self.tester).result_kind = "below_loq"

    def test_a_quantitative_way_takes_no_description(self):
        result = self.enter(value=0.008)

        with self.assertRaisesRegex(ValidationError, "quantitative results"):
            self.as_person(result, self.tester).result_kind = "descriptive"

    def test_a_descriptive_way_takes_only_a_description_printed_as_written(self):
        self.pair.result_nature = "descriptive"

        described = self.enter(value=False, value_text="Colourless", conclusion="insufficient")
        self.assertEqual((described.result_kind, described.value_display), ("descriptive", "Colourless"))
        with self.assertRaisesRegex(ValidationError, "takes a description"):
            self.as_person(described, self.tester).result_kind = "measured"

    def test_the_result_type_of_a_way_is_locked_once_a_result_uses_it(self):
        self.enter()

        with self.assertRaisesRegex(UserError, "is locked"):
            self.pair.result_nature = "descriptive"

    def test_a_result_without_a_value_suggests_no_kind_and_cannot_be_sent(self):
        result = (
            self.env[MODEL_TEST_RESULT]
            .with_user(self.tester.user_id)
            .create({"sample_test_id": self.test.id, "conclusion": "insufficient"})
        )

        self.assertIs(result.value, False)
        self.assertEqual(result.result_kind, "measured")
        self.assertFalse(result.value_display)
        self.assertFalse(result.check_preview)
        with self.assertRaises(UserError):
            self.send(result)
        result.value = 0.0
        self.assertEqual((result.result_kind, result.value_display), ("not_detected", "ND (LOD = 0.002 mg/g)"))

    def test_web_save_refuses_to_create_a_result_without_a_measurement(self):
        results = self.as_person(self.env[MODEL_TEST_RESULT], self.tester)

        with self.assertRaisesRegex(UserError, "Enter the measured value"):
            results.web_save({"sample_test_id": self.test.id, "value_text": "  "}, {})
        self.assertFalse(self.test.result_ids)

    def test_web_save_accepts_zero_and_a_kind_without_a_value_and_refuses_to_clear_both(self):
        results = self.as_person(self.env[MODEL_TEST_RESULT], self.tester)
        [reading] = results.web_save({"sample_test_id": self.test.id, "value": 0}, {"value": {}})
        result = results.browse(reading["id"])
        self.assertEqual(reading["value"], 0)

        result.web_save({"value": False, "result_kind": "not_detected"}, {})

        with self.assertRaisesRegex(UserError, "Enter the measured value"):
            result.web_save({"result_kind": "measured"}, {})
        self.assertIs(result.value, False)
        self.assertEqual(result.result_kind, "not_detected")

    def test_the_tester_may_change_the_suggested_kind_and_the_reading_stays(self):
        result = self.enter(value=0.004, conclusion="insufficient")
        self.assertEqual((result.result_kind, result.value_display), ("below_loq", "< 0.006 mg/g"))

        self.as_person(result, self.tester).write({"result_kind": "measured", "conclusion": "insufficient"})

        self.assertEqual((result.value, result.value_display), (0.004, "0.004"))
        self.assertEqual(result.system_assessment, "review")
        self.send(result)
        with self.assertRaises(UserError):
            self.as_person(result, self.tester).write({"result_kind": "below_loq"})

    def test_a_changed_kind_drops_the_conclusion_given_for_the_kind_before(self):
        result = self.as_person(self.enter(value=0.008, conclusion="pass"), self.tester)

        result.result_kind = "not_detected"

        self.assertEqual((result.value, result.result_kind, result.conclusion), (0.008, "not_detected", False))
        with self.assertRaises(UserError):
            self.send(result)
        result.write({"result_kind": "measured", "conclusion": "pass"})
        self.assertEqual(result.conclusion, "pass")

    def test_a_changed_value_suggests_the_kind_again_and_drops_the_conclusion_of_the_value_before(self):
        result = self.as_person(self.enter(value=0.004, conclusion="pass"), self.tester)
        self.assertEqual((result.result_kind, result.conclusion), ("below_loq", "pass"))

        result.value = 0.012

        self.assertEqual((result.value, result.result_kind, result.conclusion), (0.012, "measured", False))
        self.assertEqual((result.value_display, result.system_assessment), ("0.012", "fail"))
        with self.assertRaises(UserError):
            self.send(result)

    def test_a_value_saved_with_its_conclusion_or_unchanged_keeps_them(self):
        result = self.as_person(self.enter(value=0.012, conclusion="fail"), self.tester)

        result.write({"value": 0.012, "value_decimals": 4})
        self.assertEqual(result.conclusion, "fail")
        result.write({"value": 0.008, "conclusion": "pass"})

        self.assertEqual((result.value, result.conclusion), (0.008, "pass"))

    def test_a_new_version_keeps_what_the_replaced_one_copied(self):
        result = self.enter()
        self.send(result)
        self.approve(result)
        self.applicability.lod = 0.004

        version = result._new_version(self.env[MODEL_CHANGE_REQUEST].new({"requested_change": "Fix the value"}))

        self.assertEqual((version.parameter_method_id, version.lod), (self.pair, 0.002))
        self.assertTrue(version.comparison_requested)
        self.assertEqual(version.conclusion, "pass")
