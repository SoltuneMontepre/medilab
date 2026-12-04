from datetime import date, datetime
from unittest.mock import patch

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.feasibility import IMPACT_INFEASIBLE
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REQUEST

WRITES = ("INSERT", "UPDATE", "DELETE")


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestScheduleReadOnly(SchedulingCase):
    """The order's simulation, the priority check and the due date check only read; an urgent test of the department
    waits in its plan."""

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.requests = self.env[MODEL_TEST_REQUEST]
        self.urgent = self.new_test()
        self.testing_task(self.urgent, self.tester)
        self.urgent.with_user(self.tester.user_id)._mark_urgent("The customer needs it for a recall")
        self.normal = self.new_test()
        self.testing_task(self.normal, self.other_tester)

    def writes_during(self, work):
        """The statements that write to the database while the work runs."""
        self.env.flush_all()
        cursor_class = type(self.env.cr)
        real_execute = cursor_class.execute
        statements = []

        def execute(cursor, query, params=None, log_exceptions=True):
            statements.append(str(getattr(query, "code", query)))
            return real_execute(cursor, query, params, log_exceptions)

        with patch.object(cursor_class, "execute", execute):
            result = work()
            self.env.flush_all()
        return result, [statement for statement in statements if statement.lstrip().upper().startswith(WRITES)]

    def test_the_order_simulation_writes_nothing(self):
        result, writes = self.writes_during(lambda: self.requests._simulate_ways([self.pair] * 3, MONDAY))

        self.assertTrue(result["finish"])
        self.assertEqual(writes, [])

    def test_the_priority_check_places_the_order_after_urgent_work_and_writes_nothing(self):
        result, writes = self.writes_during(
            lambda: self.requests._classify_priority(self.requests._priority_runs([(0, self.pair)]), date(2026, 10, 14))
        )

        self.assertNotEqual(result["impact"], IMPACT_INFEASIBLE, result)
        self.assertEqual(writes, [])

    def test_the_due_date_check_writes_nothing(self):
        _result, writes = self.writes_during(lambda: self.normal._check_due_date(datetime(2026, 10, 13, 17, 0)))

        self.assertEqual(writes, [])
