from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_SAMPLE_TEST, MODEL_TEST_REQUEST

# The queries the plan and the order's simulation make for each test they place, at most.
PLAN_QUERIES_PER_TEST = 40
SIMULATION_QUERIES_PER_TEST = 12


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestPlanQueryCounts(SchedulingCase):
    """The plan and the order's simulation make a bounded number of queries for each test they place."""

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.bookings = self.env[MODEL_MACHINE_BOOKING].sudo()

    def queued(self, count):
        tests = self.env[MODEL_SAMPLE_TEST].concat(*(self.new_test() for _ in range(count)))
        for test in tests:
            self.testing_task(test, self.tester)
        return tests

    def queries(self, work):
        self.env.flush_all()
        self.env.invalidate_all()
        before = self.env.cr.sql_log_count
        work()
        self.env.flush_all()
        return self.env.cr.sql_log_count - before

    def test_the_plan_makes_a_bounded_number_of_queries_for_each_test(self):
        self.queued(5)
        few = self.queries(lambda: self.bookings._plan(self.department))
        self.queued(10)
        many = self.queries(lambda: self.bookings._plan(self.department))

        self.assertLessEqual(many - few, 10 * PLAN_QUERIES_PER_TEST, (few, many))

    def test_the_simulation_makes_a_bounded_number_of_queries_for_each_test(self):
        requests = self.env[MODEL_TEST_REQUEST]
        few = self.queries(lambda: requests._simulate_ways([self.pair] * 5, MONDAY + timedelta(hours=1)))
        many = self.queries(lambda: requests._simulate_ways([self.pair] * 15, MONDAY + timedelta(hours=1)))

        self.assertLessEqual(many - few, 10 * SIMULATION_QUERIES_PER_TEST, (few, many))
