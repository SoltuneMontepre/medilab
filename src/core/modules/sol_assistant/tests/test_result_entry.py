from odoo.tests import tagged

from odoo.addons.sol_assistant.operations.results import draft_to_send, enter_results, enter_summary
from odoo.addons.sol_assistant.services.operations import OperationRefused
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.tests.result_case import ResultCase


@tagged("post_install", "-at_install")
class ResultEntryTest(ResultCase):
    """The assistant enters a tester's results as the result form does: the value as written, against the sample's
    regulation limit of at most 0.01 mg/g, and refuses what the form would refuse before any card offers it."""

    def entry(self, **values):
        return {"entries": [{"sample_test_id": self.test.id, **values}]}

    def as_tester(self):
        return self.env(user=self.tester.user_id)

    def card(self, **values):
        return enter_summary(self.as_tester(), self.entry(**values))

    def enter(self, **values):
        data = enter_results(self.as_tester(), self.entry(**values))
        return self.env[MODEL_TEST_RESULT].browse([result["id"] for result in data["results"]])

    def test_a_value_with_a_decimal_comma_is_saved_with_the_decimals_written(self):
        result = self.enter(value="0,0080", conclusion="pass")
        self.assertAlmostEqual(result.value, 0.008)
        self.assertEqual(result.value_decimals, 4)
        self.assertEqual(result.conclusion, "pass")

    def test_the_card_shows_the_regulation_limit_the_value_is_compared_with(self):
        card = self.card(value="0.008", conclusion="pass")
        self.assertIn("≤ 0.01 ", str(card))
        self.assertFalse([warning for warning in card["warnings"] if warning.get("acknowledge")])

    def test_entering_again_changes_the_draft_instead_of_adding_a_result(self):
        first = self.enter(value="0.008", conclusion="pass")
        second = self.enter(value="0.009")
        self.assertEqual(first, second)
        self.assertAlmostEqual(second.value, 0.009)
        self.assertEqual(self.env[MODEL_TEST_RESULT].search_count([("sample_test_id", "=", self.test.id)]), 1)

    def test_a_value_outside_the_limit_assessed_as_a_pass_is_warned_and_never_sent(self):
        card = self.card(value="0.02", conclusion="pass")
        self.assertTrue([warning for warning in card["warnings"] if "cannot pass" in warning["text"]])
        self.enter(value="0.02", conclusion="pass")
        with self.assertRaisesRegex(OperationRefused, "cannot pass"):
            draft_to_send(self.as_tester(), {"sample_test_id": self.test.id})

    def test_numbers_the_form_would_misread_are_refused(self):
        for written in ("1.234,5", "0.008 mg/g", "1e-3", "≈0.008", ""):
            with self.subTest(written=written), self.assertRaisesRegex(OperationRefused, "not one number"):
                self.card(value=written)

    def test_a_value_in_another_unit_is_refused(self):
        with self.assertRaisesRegex(OperationRefused, "is entered in"):
            self.card(value="8", unit="µg/kg")

    def test_a_test_given_twice_is_refused(self):
        entry = {"sample_test_id": self.test.id, "value": "0.008"}
        with self.assertRaisesRegex(OperationRefused, "each sample test once"):
            enter_summary(self.as_tester(), {"entries": [entry, entry]})

    def test_an_unknown_conclusion_is_refused(self):
        with self.assertRaisesRegex(OperationRefused, "must be one of"):
            self.card(value="0.008", conclusion="đạt")

    def test_a_parameter_the_regulation_does_not_limit_takes_no_conclusion(self):
        arsenic = self.add_test()
        with self.assertRaisesRegex(OperationRefused, "outside the requested regulation comparison"):
            enter_summary(
                self.as_tester(), {"entries": [{"sample_test_id": arsenic.id, "value": "0.1", "conclusion": "pass"}]}
            )

    def test_a_number_is_never_entered_as_a_text_on_a_quantitative_way(self):
        with self.assertRaisesRegex(OperationRefused, "never a text"):
            self.card(text="Không phát hiện", conclusion="pass")

    def test_a_text_is_refused_on_a_quantitative_way_also_over_a_numeric_draft(self):
        self.enter(value="0.008", conclusion="pass")
        with self.assertRaisesRegex(OperationRefused, "never a text"):
            self.card(text="Không phát hiện")

    def test_a_value_below_the_loq_is_reported_below_the_loq_by_the_system(self):
        self.applicability.loq = 0.005
        card = self.card(value="0.001", conclusion="pass")
        self.assertIn("< 0.005", str(card))
        result = self.enter(value="0.001", conclusion="pass")
        self.assertEqual((result.result_kind, result.value_display), ("below_loq", "< 0.005 mg/g"))
        self.assertAlmostEqual(result.value, 0.001)

    def test_the_person_may_report_a_result_not_detected_without_a_value(self):
        result = self.enter(kind="not_detected", conclusion="pass")
        self.assertEqual((result.result_kind, result.value), ("not_detected", False))

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaisesRegex(OperationRefused, "must be one of"):
            self.card(value="0.008", kind="descriptive")

    def test_another_testers_test_is_not_entered(self):
        other_env = self.env(user=self.other_tester.user_id)
        with self.assertRaises(Exception):
            enter_results(other_env, self.entry(value="0.008"))
