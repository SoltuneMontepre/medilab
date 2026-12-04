from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.fields import Domain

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
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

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
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_MISSED,
            booking,
            f"machine_booking:{booking.id}:{booking.starts_at}:missed",
            lambda env: env._(
                "%(booking)s was due to start at %(start)s and has not started: start it or reschedule it.",
                booking=booking.display_name,
                start=notice_datetime(env, booking.starts_at),
            ),
            subject=booking.display_name,
            partners=booking.person_id.user_id.partner_id | booking.department_id.manager_id.user_id.partner_id,
        )

    def _overrun_bookings(self):
        """The machine bookings whose end passed while they still hold their machine: their result is not entered and
        their measurement is not marked finished. A measurement whose head approved a later end overruns once that end
        passes."""
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        now = fields.Datetime.now()
        return bookings.search(
            Domain("status", "in", ("scheduled", "in_progress"))
            & Domain("machine_id", "!=", False)
            & Domain("ends_at", "<", now)
            & Domain("sample_test_id.status", "!=", "cancelled")
            & ~bookings._overrun_held_domain(now)
        )

    @staticmethod
    def _overrun_end(booking):
        """The end a booking overran: the end its head approved, or its own."""
        return (booking.overrun_state == "extended" and booking.estimated_end) or booking.ends_at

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
            self.queue(
                MACHINE_BOOKINGS_OVERRUN_JOB, f"machine_booking:{booking.id}:{self._overrun_end(booking)}", booking
            )

    def _handle_machine_bookings_overrun(self, item):
        booking = item._document()
        if not booking or not booking.exists() or booking not in self._overrun_bookings():
            return
        end = self._overrun_end(booking)
        booking._mark_overdue()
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

        def body(env):
            text = env._(
                "%(booking)s on %(machine)s ended at %(end)s without its result or a finished measurement, so it "
                "still holds the machine.",
                booking=booking.display_name,
                machine=booking.machine_id.display_name,
                end=notice_datetime(env, end),
            )
            if following:
                text += " " + env._(
                    "At risk: %s.", ", ".join(next_booking.display_name or "" for next_booking in following)
                )
            return text

        bookings = booking | following
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_OVERRUN,
            booking,
            f"machine_booking:{booking.id}:{end}:overrun",
            body,
            subject=booking.display_name,
            partners=bookings.person_id.user_id.partner_id | bookings.department_id.manager_id.user_id.partner_id,
        )
