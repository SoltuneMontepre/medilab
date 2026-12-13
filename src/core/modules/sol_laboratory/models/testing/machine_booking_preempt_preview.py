from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PREEMPT,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import OPEN_STATUSES
from odoo.addons.sol_laboratory.models.testing.machine_booking_book_preview import _string
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime
from odoo.addons.sol_laboratory.services.type_values import value_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_preempt as MachineBookingPreemptPreviewBase
else:
    MachineBookingPreemptPreviewBase = object

# Time the preview shows after the priority test's due date, or around the chosen booking without one.
PREVIEW_MARGIN = timedelta(days=1)


# Nhường Lịch Cho Việc Ưu Tiên: the bookings the Lab Head may preempt on a timeline up to the priority test's due
# date, and what preempting the chosen one frees.
class MachineBookingPreemptPreview(models.TransientModel, MachineBookingPreemptPreviewBase):
    _inherit = MODEL_MACHINE_BOOKING_PREEMPT

    @api.model
    def get_preview(self, booking_id, priority_test_id):
        """The machines of the bookings that can be preempted for the priority test, each with its open bookings from
        now to a day after the test's due date, those that can be preempted marked, and the verdict on the chosen
        booking. Without a priority test, the chosen booking's machine around it. Nothing is written."""
        bookings = self.env[MODEL_MACHINE_BOOKING]
        bookings._check_preempts()
        booking = bookings.sudo().browse(booking_id or []).exists()
        test = self.env[MODEL_SAMPLE_TEST].sudo().browse(priority_test_id or []).exists()
        now = fields.Datetime.now().replace(minute=0, second=0, microsecond=0)
        if test:
            candidates = bookings._preemptable_for(test)
            first = min((value_as(item.ends_at, datetime) for item in candidates if item.ends_at), default=now)
            due = value_as(test.due_date, datetime) if test.due_date else first
            window_end = max(due, first) + PREVIEW_MARGIN
        else:
            candidates = booking
            window_end = booking.ends_at + PREVIEW_MARGIN if booking.ends_at else now
        if booking.ends_at:
            window_end = max(window_end, booking.ends_at + timedelta(hours=1))
        shown = candidates.filtered(lambda item: bool(item.starts_at) and item.starts_at < window_end)
        machines = shown.machine_id.sorted("display_name")
        return {
            **self._preview_verdict(booking, test, candidates),
            "window_start": _string(now),
            "window_end": _string(window_end),
            "due": _string(test.due_date),
            "hidden": len(candidates - shown),
            "lanes": [self._preview_lane(machine, candidates, booking, now, window_end) for machine in machines],
        }

    @api.model
    def _preview_lane(self, machine, candidates, booking, start, end):
        """The machine's open bookings between start and end, with whether each can be preempted or is chosen."""
        found = (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("machine_id", "=", machine.id)
                & Domain("status", "in", OPEN_STATUSES)
                & Domain("starts_at", "<", end)
                & Domain("ends_at", ">", start),
                order="starts_at",
            )
        )
        return {
            "id": machine.id,
            "name": machine.display_name,
            "items": [
                {
                    "id": item.id,
                    "name": item.display_name,
                    "label": item.sample_test_id.display_name,
                    "person": item.person_id.name or "",
                    "start": _string(item.starts_at),
                    "end": _string(item.ends_at),
                    "due": _string(item.due_date),
                    "priority": item.sample_test_id.priority or "normal",
                    "candidate": item in candidates,
                    "chosen": item == booking,
                }
                for item in found
            ],
        }

    @api.model
    def _preview_verdict(self, booking, test, candidates):
        """What preempting the booking frees, and whether that is before the priority test's due date."""
        if not booking:
            if not test:
                message = self.env._("Choose the test the slot is for, or a booking, to see the schedule.")
            elif candidates:
                message = self.env._("Click a booking on the timeline to choose it.")
            else:
                message = self.env._(
                    "No booking of lower priority uses a machine or tester %s can use.", test.display_name
                )
            return {"tone": "secondary", "message": message}
        frees = self.env._(
            "Frees %(resources)s from %(start)s to %(end)s; %(test)s goes back to the plan.",
            resources=" · ".join(filter(None, (booking.machine_id.display_name, booking.person_id.name))),
            start=notice_datetime(self.env, booking.starts_at),
            end=notice_datetime(self.env, booking.ends_at),
            test=booking.sample_test_id.display_name,
        )
        if test.due_date and booking.starts_at and booking.starts_at >= test.due_date:
            return {
                "tone": "warning",
                "message": self.env._(
                    "%(frees)s It starts after %(test)s is due, so it does not help it meet its date.",
                    frees=frees,
                    test=test.display_name,
                ),
            }
        return {"tone": "success" if test else "info", "message": frees}
