from datetime import date

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.feasibility import (
    ANSWER_NO,
    ANSWER_UNKNOWN,
    ANSWER_YES,
    REASON_CANNOT_PERFORM_YET,
    REASON_DATE_PASSED,
    REASON_LAB_DATA_INCOMPLETE,
    REASON_NO_EQUIPMENT,
    REASON_NOT_BEFORE_DATE,
    REASON_SUBCONTRACTOR_UNAVAILABLE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_SUBCONTRACTOR,
    MODEL_TEST_REQUEST,
    MODEL_TESTING_METHOD,
)

FRIDAY = date(2026, 10, 16)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestRequestFeasibility(SchedulingCase):
    """An order of lead tests on bottled water, received on Monday at 08:00; the fast and the slow machine run lead."""

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.requests = self.env[MODEL_TEST_REQUEST]
        self.pair.turnaround_days = 1

    def check(self, ways, answer_date=FRIDAY):
        return self.requests._feasibility(
            [(number, way, self.sample_type) for number, way in enumerate(ways)], MONDAY, answer_date
        )

    def answers(self, result):
        return (
            result["can_perform"],
            result["can_perform_reason"],
            result["in_time"],
            result["in_time_reason"],
        )

    def subcontracted(self, **values):
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"})
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": self.parameter.id,
                "method_id": self.pair.method_id.id,
                "subcontractor_id": subcontractor.id,
                "turnaround_days": 3,
                **values,
            }
        )
        self.offer(self.parameter, self.sample_type, way)
        way.duration_minutes = 0
        return way, subcontractor

    def test_an_order_the_laboratory_can_do_by_its_date_is_yes_to_both(self):
        result = self.check([self.pair] * 2)

        self.assertEqual(self.answers(result), (ANSWER_YES, False, ANSWER_YES, False))
        self.assertEqual(result["earliest_date"], date(2026, 10, 14))

    def test_no_machine_in_use_with_a_valid_calibration_is_no_suitable_equipment(self):
        (self.fast | self.slow).write({"status": "under_repair"})

        self.assertEqual(self.answers(self.check([self.pair])), (ANSWER_NO, REASON_NO_EQUIPMENT, ANSWER_UNKNOWN, False))

    def test_a_way_nobody_of_its_department_may_test_cannot_be_performed_yet(self):
        self.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", self.parameter.id)]).unlink()

        self.assertEqual(
            self.answers(self.check([self.pair])), (ANSWER_NO, REASON_CANNOT_PERFORM_YET, ANSWER_UNKNOWN, False)
        )

    def test_a_way_without_a_machine_or_a_duration_cannot_be_performed_yet(self):
        sensory = self.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 3215-79", "name": "Sensory evaluation", "field_id": self.testing_field.id}
        )
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": sensory.id, "department_id": self.department.id}
        )
        self.offer(self.parameter, self.sample_type, way)
        way.duration_minutes = 0

        self.assertEqual(self.answers(self.check([way])), (ANSWER_NO, REASON_CANNOT_PERFORM_YET, ANSWER_UNKNOWN, False))

    def test_an_archived_subcontractor_cannot_take_the_test(self):
        way, subcontractor = self.subcontracted()
        self.archive_in_use(subcontractor)

        self.assertEqual(
            self.answers(self.check([way])), (ANSWER_NO, REASON_SUBCONTRACTOR_UNAVAILABLE, ANSWER_UNKNOWN, False)
        )

    def test_a_subcontracted_way_without_a_turnaround_is_not_yet_assessable(self):
        way, _subcontractor = self.subcontracted()
        way.turnaround_days = 0
        self.assertFalse(way.turnaround_days, "Precondition")

        self.assertEqual(
            self.answers(self.check([way])), (ANSWER_YES, False, ANSWER_UNKNOWN, REASON_LAB_DATA_INCOMPLETE)
        )

    def test_an_order_that_cannot_finish_by_its_date_gives_the_earliest_date(self):
        result = self.check([self.pair] * 30, answer_date=date(2026, 10, 14))

        self.assertEqual(self.answers(result), (ANSWER_YES, False, ANSWER_NO, REASON_NOT_BEFORE_DATE))
        self.assertGreater(result["earliest_date"], date(2026, 10, 14))

    def test_a_date_that_has_passed_is_not_in_time(self):
        result = self.check([self.pair], answer_date=date(2026, 10, 9))

        self.assertEqual(self.answers(result), (ANSWER_YES, False, ANSWER_NO, REASON_DATE_PASSED))

    def test_tests_outside_the_accreditation_scope_change_neither_answer(self):
        result = self.check([self.pair] * 2)

        self.assertEqual(result["unmarked"], 2)
        self.assertEqual(self.answers(result), (ANSWER_YES, False, ANSWER_YES, False))
