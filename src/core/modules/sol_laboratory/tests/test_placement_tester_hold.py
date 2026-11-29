from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .assertions import assert_instance
from .schedule_invariants_case import ScheduleInvariantsCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_AUTHORIZATION, MODEL_TEST_REQUEST


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestPlacementTesterHold(ScheduleInvariantsCase):
    """Only the tester may test lead, which both the fast and the slow machine run; nobody has taken the tasks yet."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.env[MODEL_PARAMETER_AUTHORIZATION].search(
            [("parameter_id", "=", cls.parameter.id), ("person_id", "!=", cls.tester.id)]
        ).unlink()

    def queued(self, count):
        """Lead tests received by the department, whose testing tasks wait in its queue."""
        tests = self.env["medilab.sample.test"].concat(*(self.new_test() for _ in range(count)))
        for test in tests:
            self.testing_task(test)
        return tests

    def test_two_queued_tests_do_not_count_on_the_one_tester_at_once(self):
        tests = self.queued(2)

        (first_start, first_end), (second_start, _end) = sorted(
            (booking.starts_at, booking.ends_at) for booking in tests.booking_ids
        )
        self.assertEqual(first_start, MONDAY)
        self.assertGreaterEqual(assert_instance(second_start, datetime), assert_instance(first_end, datetime))
        self.assert_schedule_invariants(tests)

    def test_the_simulation_finishes_queued_work_when_the_plan_does(self):
        # The order's simulation, before the samples arrive, and the plan, once they have, of the same two lead tests.
        simulated = self.env[MODEL_TEST_REQUEST]._simulate_ways([self.pair] * 2, MONDAY)

        tests = self.queued(2)

        self.assertEqual(max(tests.booking_ids.mapped("ends_at")), simulated["finish"])
        self.assertEqual(simulated["finish"], MONDAY + timedelta(minutes=90))
