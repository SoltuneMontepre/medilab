from datetime import datetime

from psycopg2 import IntegrityError

from odoo.fields import Domain
from odoo.tests import tagged
from odoo.tools import mute_logger

from .statistics_case import DUE, StatisticsCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_TESTING_STATISTIC,
    MODEL_TESTING_STATISTIC_PERIOD,
)
from odoo.addons.sol_laboratory.constants.statistics import STATISTICS_FROM, STATISTICS_TO, TREND_FROM, TREND_TO

MEASURES = ("completed", "on_time", "turnaround_days", "overdue", "retests", "bookings", "booked_hours")
OCTOBER = ("2026-10-01", "2026-10-31")
NOVEMBER = ("2026-11-01", "2026-11-30")


@tagged("post_install", "-at_install")
class TestTestingStatistics(StatisticsCase):
    """The fixture of StatisticsCase, read through the statistics' rows."""

    def statistics(self, period=OCTOBER, person=None, department=None):
        """The measures of the period by department, as the person reads them."""
        rows = self.env[MODEL_TESTING_STATISTIC].with_context(**{STATISTICS_FROM: period[0], STATISTICS_TO: period[1]})
        if person:
            rows = rows.with_user(person.user_id)
        domain = Domain("department_id", "=", department.id) if department else Domain.TRUE
        aggregates = {name: f"{name}:{rows._fields[name].aggregator}" for name in MEASURES}
        groups = rows.formatted_read_group(domain, ["department_id"], list(aggregates.values()))
        return {
            group["department_id"][0]: {name: group[aggregate] for name, aggregate in aggregates.items()}
            for group in groups
            if group["department_id"]
        }

    def test_every_measure_of_each_department(self):
        statistics = self.statistics()

        self.assertEqual(
            statistics[self.department.id],
            {
                "completed": 1,
                "on_time": 100.0,
                "turnaround_days": 4.0,
                "overdue": 1,
                "retests": 0,
                "bookings": 1,
                "booked_hours": 1.0,
            },
        )
        microbiology = statistics[self.microbiology.id]
        self.assertEqual((microbiology["completed"], microbiology["on_time"]), (1, 0.0))
        self.assertAlmostEqual(microbiology["turnaround_days"], 10.0)
        self.assertEqual((microbiology["overdue"], microbiology["retests"], microbiology["bookings"]), (0, 1, 0))

    def test_a_test_finished_after_the_period_is_overdue_in_it(self):
        statistics = self.statistics(("2026-10-01", "2026-10-10"))

        # The cancelled test and the open one; arsenic, approved on 12 October, in Microbiology.
        self.assertEqual(
            (statistics[self.department.id]["overdue"], statistics[self.department.id]["completed"]), (2, 1)
        )
        self.assertEqual(
            (statistics[self.microbiology.id]["overdue"], statistics[self.microbiology.id]["completed"]), (1, 0)
        )
        self.assertEqual(statistics[self.microbiology.id]["retests"], 1)

    def test_a_test_whose_sample_reached_no_department_is_never_overdue(self):
        rows = self.env[MODEL_TESTING_STATISTIC].with_context(
            **{STATISTICS_FROM: OCTOBER[0], STATISTICS_TO: OCTOBER[1]}
        )

        self.assertFalse(rows.search_count([("sample_test_id", "=", self.unreached.id)]))

    def test_a_period_without_approvals_has_no_share_or_turnaround(self):
        statistics = self.statistics(NOVEMBER)

        self.assertEqual(statistics[self.department.id]["completed"], 0)
        self.assertFalse(statistics[self.department.id]["on_time"])
        self.assertFalse(statistics[self.department.id]["turnaround_days"])
        self.assertEqual(statistics[self.department.id]["overdue"], 1)

    def test_sending_a_result_back_leaves_its_first_approval_in_its_period(self):
        october, november = self.statistics(), self.statistics(NOVEMBER)

        self.lead._send_back("Check the blank again.")

        self.assertEqual(self.test.first_approved_at, datetime(2026, 10, 6, 8, 0))
        self.assertEqual(self.statistics(), october)
        self.assertEqual(self.statistics(NOVEMBER), november)

    def test_a_correction_is_no_retest_and_leaves_the_first_approval(self):
        october = self.statistics()

        version = self.lead._new_version(
            self.env[MODEL_CHANGE_REQUEST].new({"requested_change": "Report the value in µg/L."})
        )

        self.assertEqual(version.replaces_id, self.lead)
        self.assertEqual(self.statistics(), october)
        self.assertEqual(self.statistics(NOVEMBER)[self.department.id]["retests"], 0)

    def test_a_cancelled_booking_is_no_workload(self):
        self.booking(datetime(2026, 10, 20, 8, 0), "cancelled")

        self.assertEqual(self.statistics()[self.department.id]["bookings"], 1)

    def test_a_test_cancelled_with_its_request_keeps_when(self):
        test = self.new_test(DUE)

        test.sample_id.request_id.action_cancel()

        self.assertEqual(test.status, "cancelled")
        self.assertTrue(test.cancelled_at)

    def test_a_head_reads_only_the_statistics_of_their_department(self):
        self.grant(self.head, "testing_statistic.read.own_department")

        statistics = self.statistics(person=self.head)

        self.assertEqual(set(statistics), {self.department.id})
        self.assertFalse(self.statistics(person=self.head, department=self.microbiology))

    def test_the_lab_head_filtering_a_department_reads_what_its_head_reads(self):
        lab_head = self.create_person("Vu Thi Lan", login="lan.vu", permissions=("testing_statistic.read.all",))
        self.grant(self.head, "testing_statistic.read.own_department")

        self.assertLessEqual({self.department.id, self.microbiology.id}, set(self.statistics(person=lab_head)))
        self.assertEqual(
            self.statistics(person=lab_head, department=self.department), self.statistics(person=self.head)
        )

    def test_a_period_ends_on_or_after_its_first_day(self):
        with self.assertRaises(IntegrityError), mute_logger("odoo.sql_db"), self.cr.savepoint():
            self.env[MODEL_TESTING_STATISTIC_PERIOD].create({"date_from": "2026-10-31", "date_to": "2026-10-01"})

    def test_the_period_opens_the_statistics_of_its_days(self):
        period = self.env[MODEL_TESTING_STATISTIC_PERIOD].create({"date_from": OCTOBER[0], "date_to": OCTOBER[1]})

        action = period.action_show()

        self.assertEqual(
            action["context"],
            {STATISTICS_FROM: OCTOBER[0], STATISTICS_TO: OCTOBER[1], TREND_FROM: OCTOBER[0], TREND_TO: OCTOBER[1]},
        )
