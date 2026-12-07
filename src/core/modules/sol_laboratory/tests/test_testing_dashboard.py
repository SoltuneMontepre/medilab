from typing import TYPE_CHECKING, Literal

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .statistics_case import StatisticsCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TESTING_STATISTIC

if TYPE_CHECKING:
    from odoo.orm.identifiers import IdType

OCTOBER = ("2026-10-01", "2026-10-31")


@tagged("post_install", "-at_install")
class TestTestingDashboard(StatisticsCase):
    """The fixture of StatisticsCase, read through the testing dashboard."""

    def dashboard(self, period: tuple[str, str] = OCTOBER, person=None, department: "IdType | Literal[False]" = False):
        model = self.env[MODEL_TESTING_STATISTIC]
        if person:
            model = model.with_user(person.user_id)
        date_from, date_to = period
        return model.get_dashboard_data(date_from, date_to, department)

    def rows(self, data):
        return {row["id"]: row for row in data["tests"]}

    def test_each_test_counts_as_the_statistics_count_it(self):
        rows = self.rows(self.dashboard())

        lead, arsenic, overdue = rows[self.test.id], rows[self.arsenic.id], rows[self.overdue.id]
        self.assertTrue(lead["is_received"] and lead["is_completed"] and lead["on_time"])
        self.assertAlmostEqual(lead["tat_days"], 4.0)
        self.assertFalse(arsenic["on_time"])
        self.assertAlmostEqual(arsenic["tat_days"], 10.0)
        self.assertEqual(arsenic["department_id"], self.microbiology.id)
        self.assertTrue(overdue["is_open"] and overdue["is_overdue"])
        self.assertAlmostEqual(overdue["days_overdue"], 22 + 7 / 24, places=3)
        self.assertNotIn(self.unreached.id, rows)
        self.assertFalse(rows[self.cancelled.id]["is_open"])

    def test_the_figures_add_up_the_period(self):
        kpis = self.dashboard(department=self.department.id)["kpis"]["current"]

        self.assertEqual((kpis["completed"], kpis["in_progress"], kpis["overdue"]), (1, 1, 1))
        self.assertAlmostEqual(kpis["tat_days"], 4.0)
        self.assertEqual(kpis["on_time"], 100.0)

    def test_the_previous_period_has_as_many_days(self):
        data = self.dashboard(department=self.department.id)

        self.assertEqual((data["period"]["previous_from"], data["period"]["previous_to"]), ("2026-08-31", "2026-09-30"))
        self.assertEqual(data["kpis"]["previous"]["completed"], 0)
        self.assertIsNone(data["kpis"]["previous"]["on_time"])

    def test_bookings_count_as_workload_per_person(self):
        people = {person["id"]: person for person in self.dashboard()["people"]}

        self.assertEqual((people[self.tester.id]["bookings"], people[self.tester.id]["hours"]), (1, 1.0))

    def test_a_head_reads_only_their_department(self):
        self.grant(self.head, "testing_statistic.read.own_department")

        data = self.dashboard(person=self.head)

        self.assertEqual({row["department_id"] for row in data["tests"]}, {self.department.id})
        self.assertFalse(data["all_departments"])
        with self.assertRaises(AccessError):
            self.dashboard(person=self.head, department=self.microbiology.id)

    def test_a_person_without_the_statistics_reads_nothing(self):
        with self.assertRaises(AccessError):
            self.dashboard(person=self.tester)

    def test_a_period_ends_on_or_after_its_first_day(self):
        with self.assertRaises(UserError):
            self.dashboard(("2026-10-31", "2026-10-01"))
