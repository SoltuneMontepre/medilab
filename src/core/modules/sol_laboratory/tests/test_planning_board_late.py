from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_PLANNING_BOARD

HOUR = timedelta(hours=1)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestPlanningBoardLate(SchedulingCase):
    """The planning board lists the department's bookings that missed their start or run past their end, whatever period
    the head looks at, so its timeline shows them at the start of their machine's row."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id

    def late(self, **kwargs):
        data = self.env[MODEL_PLANNING_BOARD].with_user(self.head.user_id).get_planning_data(**kwargs)
        return {row["id"]: row for row in data["late"]}

    def booking(self):
        self.testing_task(self.test, self.tester)
        return self.schedule(self.test, self.tester)

    def test_a_booking_on_time_is_not_late(self):
        booking = self.booking()

        self.assertNotIn(booking.id, self.late())

    def test_a_missed_start_is_late_in_any_period(self):
        booking = self.booking()

        with freeze_time(MONDAY + HOUR):
            later = fields.Date.to_string(MONDAY.date() + timedelta(days=3))
            late = self.late(start=later)

        self.assertIn(booking.id, late)
        row = late[booking.id]
        self.assertEqual(
            (row["machine_id"], row["status"], row["test_id"]), (booking.machine_id.id, "scheduled", self.test.id)
        )

    def test_a_measurement_past_its_end_is_late(self):
        booking = self.booking()
        with freeze_time(booking.starts_at + timedelta(minutes=5)):
            booking.with_user(self.tester.user_id).action_start()

        with freeze_time(booking.ends_at + HOUR):
            late = self.late()

        self.assertTrue(late[booking.id]["overrun"])
