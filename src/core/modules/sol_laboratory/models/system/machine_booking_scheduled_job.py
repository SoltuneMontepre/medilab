from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.fields import Domain
from odoo.tools import format_datetime

from odoo.addons.sol_laboratory.constants.jobs import (
    MACHINE_BOOKINGS_COMBINE_RUNS_JOB,
    MACHINE_BOOKINGS_MISSED_JOB,
    MACHINE_BOOKINGS_OVERRUN_JOB,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_MACHINE_BOOKING_MISSED,
    EVENT_MACHINE_BOOKING_OVERRUN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _queue_machine_bookings_combine_runs(self):
        # Every hour, runs that came into the window are considered too.
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        scheduled = bookings.search([("status", "=", "scheduled"), ("starts_at", ">", fields.Datetime.now())])
        for department in scheduled.department_id:
            state = bookings._combine_state(department)
            self.queue(
                MACHINE_BOOKINGS_COMBINE_RUNS_JOB,
                f"combine:{department.id}:{state}",
                department,
                {"department_id": department.id, "state": state},
            )

    def _handle_machine_bookings_combine_runs(self, item):
        payload = item.payload or {}
        department = self.env[MODEL_DEPARTMENT].sudo().browse(payload.get("department_id")).exists()
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        # A newer state has its own item.
        if not department or bookings._combine_state(department) != payload.get("state"):
            return
        bookings._propose_combined_runs(department)

    def _queue_machine_bookings_missed(self):
        # The item key holds the start, so a booking rescheduled and missed again is notified again.
        for booking in self.env[MODEL_MACHINE_BOOKING].sudo().search([("is_missed", "=", True)]):
            self.queue(MACHINE_BOOKINGS_MISSED_JOB, f"machine_booking:{booking.id}:{booking.starts_at}", booking)

    def _handle_machine_bookings_missed(self, item):
        booking = item._document()
        if not booking or not booking.exists() or not booking._missed():
            return
        zone = self.env.company.tz or "UTC"
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_MISSED,
            booking,
            f"machine_booking:{booking.id}:{booking.starts_at}:missed",
            self.env._(
                "%(booking)s was due to start at %(start)s and has not started: start it or reschedule it.",
                booking=booking.display_name,
                start=format_datetime(self.env, booking.starts_at, tz=zone),
            ),
            subject=booking.display_name,
            partners=booking.person_id.user_id.partner_id | booking.department_id.manager_id.user_id.partner_id,
        )

    def _overrun_bookings(self):
        """The machine bookings whose end passed while they still hold their machine: their result is not entered and
        their measurement is not marked finished."""
        return (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("status", "in", ("scheduled", "in_progress"))
                & Domain("machine_id", "!=", False)
                & Domain("ends_at", "<", fields.Datetime.now())
                & Domain("sample_test_id.status", "!=", "cancelled")
            )
        )

    def _queue_machine_bookings_overrun(self):
        # A measurement of a cancelled test kept its place until its end, which ends it.
        ended = (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("status", "=", "in_progress")
                & Domain("ends_at", "<", fields.Datetime.now())
                & Domain("sample_test_id.status", "=", "cancelled")
            )
        )
        if ended:
            ended._set({"status": "done"})
            ended._plan(ended.department_id)
        # The item key holds the end, so a booking is notified once for each end it overruns.
        for booking in self._overrun_bookings():
            self.queue(MACHINE_BOOKINGS_OVERRUN_JOB, f"machine_booking:{booking.id}:{booking.ends_at}", booking)

    def _handle_machine_bookings_overrun(self, item):
        booking = item._document()
        if not booking or not booking.exists() or booking not in self._overrun_bookings():
            return
        # ponytail: the at-risk flag of the next bookings' sample tests is this notification until the sample test has
        # its own at-risk flag; nothing moves by itself.
        later = booking.search(
            Domain("machine_id", "=", booking.machine_id.id)
            & Domain("status", "=", "scheduled")
            & Domain("starts_at", ">=", booking.ends_at)
            & Domain("id", "!=", booking.id),
            order="starts_at",
            limit=1,
        )
        following = later and booking.search(
            Domain("machine_id", "=", booking.machine_id.id)
            & Domain("status", "=", "scheduled")
            & Domain("starts_at", "=", later.starts_at)
        )
        zone = self.env.company.tz or "UTC"
        body = self.env._(
            "%(booking)s on %(machine)s ended at %(end)s without its result or a finished measurement, so it still "
            "holds the machine.",
            booking=booking.display_name,
            machine=booking.machine_id.display_name,
            end=format_datetime(self.env, booking.ends_at, tz=zone),
        )
        if following:
            body += " " + self.env._(
                "At risk: %s.", ", ".join(next_booking.display_name or "" for next_booking in following)
            )
        bookings = booking | following
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_OVERRUN,
            booking,
            f"machine_booking:{booking.id}:{booking.ends_at}:overrun",
            body,
            subject=booking.display_name,
            partners=bookings.person_id.user_id.partner_id | bookings.department_id.manager_id.user_id.partner_id,
        )
