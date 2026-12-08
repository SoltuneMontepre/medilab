from datetime import date, timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.feasibility import (
    IMPACT_INFEASIBLE,
    IMPACT_NONE,
    IMPACT_RISK,
    IMPACT_SAFE,
    REASON_NOT_BEFORE_DATE,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

RUN = timedelta(minutes=45)


@freeze_time(MONDAY - timedelta(hours=1))
@tagged("post_install", "-at_install")
class TestPriorityImpact(PlanProposesOnly, SchedulingCase):
    """One AAS machine runs lead in 40 minutes, so a priority order and the plan's tests queue on it from Monday 08:00."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.slow.status = "under_repair"
        cls.department.manager_id = cls.head.employee_id

    def setUp(self):
        super().setUp()
        self.env.company.tz = "UTC"
        self.requests = self.env[MODEL_TEST_REQUEST]

    def runs(self):
        return self.requests._priority_runs([(0, self.pair)], MONDAY)

    def propose(self, test, person=None):
        self.testing_task(test, person or self.tester)
        return test.booking_ids

    def test_an_order_behind_all_held_work_that_meets_its_date_has_no_impact(self):
        self.propose(self.new_test())

        result = self.requests._classify_priority(self.runs(), date(2026, 10, 30))

        self.assertEqual(result["impact"], IMPACT_NONE)
        self.assertEqual([row["kind"] for row in result["rows"]], ["incoming"])

    def test_going_ahead_of_the_plan_moves_its_proposed_booking_without_writing_it(self):
        booking = self.propose(self.new_test())

        rows = assert_instance(self.runs()["ahead_rows"], list)

        self.assertEqual([(row["booking"], row["kind"]) for row in rows], [(booking, "shifted")])
        self.assertEqual(rows[0]["after"][1], MONDAY + RUN)
        self.assertEqual(booking.starts_at, MONDAY)

    def test_a_proposal_left_in_the_past_does_not_count_as_moved_by_an_order_placed_after_it(self):
        booking = self.propose(self.new_test())

        with freeze_time(MONDAY + timedelta(hours=2)):
            runs = self.requests._priority_runs([(0, self.pair)], MONDAY + timedelta(days=1))

        self.assertEqual(runs["ahead_rows"], [])
        self.assertEqual(booking.starts_at, MONDAY)

    def test_moving_work_past_its_internal_due_date_is_a_risk(self):
        booking = self.propose(self.new_test(due_date=MONDAY + RUN))

        rows = assert_instance(self.runs()["ahead_rows"], list)

        self.assertEqual([(row["booking"], row["kind"]) for row in rows], [(booking, "at_risk")])
        self.assertEqual(self.requests._impact_of(rows), IMPACT_RISK)

    def test_a_scheduled_booking_moves_only_when_lifted_and_is_a_risk(self):
        test = self.new_test()
        self.testing_task(test, self.tester)
        booking = self.schedule(test, self.tester).filtered(lambda item: item.status == "scheduled")
        self.assertEqual(booking.starts_at, MONDAY)

        runs = self.runs()

        self.assertFalse(runs["ahead_rows"])
        self.assertEqual(
            [(row["booking"], row["kind"]) for row in assert_instance(runs["lifted_rows"], list)],
            [(booking, "commitment")],
        )
        self.assertEqual(booking.status, "scheduled")
        self.assertEqual(self.env[MODEL_MACHINE_BOOKING].search_count([("status", "=", "proposed")]), 0)

    def test_a_date_that_cannot_be_met_moves_no_scheduled_booking_when_lifting_gains_no_day(self):
        test = self.new_test()
        self.testing_task(test, self.tester)
        self.schedule(test, self.tester)
        runs = self.runs()
        self.assertEqual(runs["ahead"], runs["lifted"])

        result = self.requests._classify_priority(runs, MONDAY.date() - timedelta(days=1))

        self.assertEqual((result["impact"], result["date"]), (IMPACT_INFEASIBLE, runs["ahead"]))
        self.assertEqual([row["kind"] for row in result["rows"]], ["incoming"])


@tagged("post_install", "-at_install")
class TestPriorityClassification(SchedulingCase):
    """The answer for a requested date from the three simulations: behind the held work, ahead of it, and ahead of the
    scheduled bookings that may move."""

    def runs(self, ahead_rows):
        return {
            "reason": False,
            "behind": date(2026, 10, 16),
            "ahead": date(2026, 10, 14),
            "ahead_rows": ahead_rows,
            "ahead_incoming": [],
            "lifted": date(2026, 10, 13),
            "lifted_rows": [{"kind": "commitment"}],
            "lifted_incoming": [],
            "incoming": [],
        }

    def classify(self, requested, ahead_rows=()):
        return self.env[MODEL_TEST_REQUEST]._classify_priority(self.runs(list(ahead_rows)), requested)

    def test_the_four_answers(self):
        cases = (
            (date(2026, 10, 16), (), IMPACT_NONE),
            (date(2026, 10, 14), ({"kind": "shifted"},), IMPACT_SAFE),
            (date(2026, 10, 14), ({"kind": "shifted"}, {"kind": "at_risk"}), IMPACT_RISK),
            (date(2026, 10, 13), (), IMPACT_RISK),
            (date(2026, 10, 12), (), IMPACT_INFEASIBLE),
        )
        for requested, rows, impact in cases:
            with self.subTest(requested=requested, rows=rows):
                self.assertEqual(self.classify(requested, rows)["impact"], impact)

    def test_an_infeasible_date_carries_the_earliest_arrangement_for_the_head_of_laboratory(self):
        result = self.classify(date(2026, 10, 12))

        self.assertEqual((result["date"], result["reason"]), (date(2026, 10, 13), REASON_NOT_BEFORE_DATE))
        self.assertEqual(result["rows"], [{"kind": "commitment"}])

    def test_an_infeasible_date_keeps_the_ahead_run_when_lifting_reaches_no_earlier_date(self):
        runs = self.runs([{"kind": "shifted"}]) | {"lifted": date(2026, 10, 15)}

        result = self.env[MODEL_TEST_REQUEST]._classify_priority(runs, date(2026, 10, 12))

        self.assertEqual((result["impact"], result["date"]), (IMPACT_INFEASIBLE, date(2026, 10, 14)))
        self.assertEqual(result["rows"], [{"kind": "shifted"}])

    def test_an_infeasible_date_keeps_the_ahead_run_when_lifting_reaches_the_same_day(self):
        runs = self.runs([]) | {"lifted": date(2026, 10, 14)}

        result = self.env[MODEL_TEST_REQUEST]._classify_priority(runs, date(2026, 10, 12))

        self.assertEqual((result["date"], result["rows"]), (date(2026, 10, 14), []))

    def test_an_infeasible_date_without_any_run_has_no_date_and_no_changes(self):
        runs = self.runs([]) | {"behind": False, "ahead": False, "lifted": False}

        result = self.env[MODEL_TEST_REQUEST]._classify_priority(runs, date(2026, 10, 12))

        self.assertEqual((result["impact"], result["date"], result["rows"]), (IMPACT_INFEASIBLE, False, []))

    def test_incomplete_laboratory_data_has_no_date_and_no_changes(self):
        result = self.env[MODEL_TEST_REQUEST]._classify_priority({"reason": "lab_data_incomplete"}, date(2026, 10, 12))

        self.assertEqual((result["impact"], result["date"], result["rows"]), (IMPACT_INFEASIBLE, False, []))

    def test_an_infeasible_date_falls_back_to_the_behind_run(self):
        runs = self.runs([]) | {"ahead": False, "lifted": False, "incoming": [{"kind": "incoming"}]}

        result = self.env[MODEL_TEST_REQUEST]._classify_priority(runs, date(2026, 10, 12))

        self.assertEqual((result["date"], result["rows"]), (date(2026, 10, 16), [{"kind": "incoming"}]))
