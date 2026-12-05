from datetime import UTC, timedelta
from typing import TYPE_CHECKING

import pytz
from babel.dates import format_date, format_time

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools.misc import babel_locale_parse

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import (
    EARLIEST_FREE_HORIZON,
    OPEN_STATUSES,
    _rooms_end,
    _round_up,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_book as MachineBookingBookBase
else:
    MachineBookingBookBase = object

# Time the preview shows before and after the chosen slot.
PREVIEW_MARGIN = timedelta(hours=4)
VERDICT_FREE = "free"
VERDICT_JOINS = "joins"
VERDICT_LATE = "late"
VERDICT_CONFLICT = "conflict"
VERDICT_INCOMPLETE = "incomplete"


def _string(moment):
    return fields.Datetime.to_string(moment) if moment else False


# Đặt Lịch Máy: what booking the chosen slot would do, shown while the machine, tester and start are chosen.
class MachineBookingBookPreview(models.TransientModel, MachineBookingBookBase):
    _inherit = MODEL_MACHINE_BOOKING_BOOK

    @api.model
    def get_preview(self, booking_id, machine_id, person_id, starts_at):
        """Whether the slot is free, joins a run of the same method already booked, would finish after the test's
        internal due date or is not free, and the bookings of the machine and the tester around it. A booking the user
        may not read shows only that its machine or tester is taken. Nothing is written."""
        booking = self.env[MODEL_MACHINE_BOOKING].browse(booking_id).exists()
        if not booking:
            return {"verdict": VERDICT_INCOMPLETE}
        booking.check_access("read")
        booking = booking.sudo()
        machine = self.env[MODEL_MACHINE].sudo().browse(machine_id or [])
        person = self.env[MODEL_PERSON].sudo().browse(person_id or [])
        start = fields.Datetime.to_datetime(starts_at) if starts_at else None
        way = booking._proposed_way()
        length = booking._method_length(machine, way) if way else None
        if not start or not person or not length:
            return {"verdict": VERDICT_INCOMPLETE, "message": self._incomplete_message(person, start, length, way)}
        start = _round_up(start)
        end = start + length
        due = booking.sample_test_id.due_date
        verdict, message, earliest = self._verdict(booking, machine, person, way, start, length)
        window_start = start - PREVIEW_MARGIN
        window_end = max(end, earliest + length if earliest else end) + PREVIEW_MARGIN
        return {
            "verdict": verdict,
            "message": message,
            "start": _string(start),
            "end": _string(end),
            "due": _string(due),
            "earliest": _string(earliest),
            "window_start": _string(window_start),
            "window_end": _string(window_end),
            "machine": machine.display_name or "",
            "person": person.display_name or "",
            "lanes": self._preview_lanes(booking, machine, person, window_start, window_end),
            "approval": self._approval_note(booking, verdict),
        }

    def _approval_note(self, booking, verdict):
        """For a tester, that a slot ending after the due date waits for the head, and keeps their reserved slot."""
        if verdict != VERDICT_LATE or self.env[MODEL_MACHINE_BOOKING].browse(booking.id).can_book:
            return ""
        if booking.status != "scheduled":
            return self.env._("Needs your head's approval.")
        moment = booking.starts_at.replace(tzinfo=UTC).astimezone(pytz.timezone(self.env.company.tz or "UTC"))
        locale = babel_locale_parse(self.env.lang or "en_US")
        kept = locale.datetime_formats["medium"].format(
            format_time(moment, "short", locale=locale), format_date(moment, "medium", locale=locale)
        )
        return self.env._("Needs your head's approval. You keep %s until then.", kept)

    def _incomplete_message(self, person, start, length, way):
        if not way:
            return self.env._("This test has no way of testing yet.")
        if not person:
            return self.env._("Choose the tester to see whether the slot is free.")
        if length is None:
            return self.env._("Choose a machine linked to the testing method.")
        if not length:
            return self.env._("The way of testing has no duration.")
        return self.env._("Choose the start to see whether the slot is free.")

    def _verdict(self, booking, machine, person, way, start, length):
        """The verdict on the slot, its explanation and, when it is not free, the earliest free start after it."""
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        rooms = bookings._room_steps(way)
        sample = booking.sample_test_id.sample_id
        pinned = bookings.search(
            [
                ("department_id", "=", booking.department_id.id),
                ("status", "=", "proposed"),
                ("is_pinned", "=", True),
                ("id", "!=", booking.id),
            ]
        )
        until = start + max(length, _rooms_end(rooms))

        def free_from(machine_, person_, rooms_=(), not_after=until):
            return bookings._free_slot(
                machine_,
                length,
                person_,
                not_after,
                start,
                booking,
                rooms=rooms_,
                way=way,
                sample=sample,
                planned=pinned,
            )

        refusal = machine and booking._machine_refusal(machine, start, start + length)
        if refusal or free_from(machine, person, rooms) != start:
            earliest = free_from(machine, person, rooms, not_after=start + EARLIEST_FREE_HORIZON)
            return VERDICT_CONFLICT, refusal or self._busy_reason(free_from, machine, person, rooms), earliest
        due = booking.sample_test_id.due_date
        if due and start + length > due:
            return (
                VERDICT_LATE,
                self.env._("The slot is free, but the test would finish after its internal due date."),
                None,
            )
        sharing = (
            bookings.search_count(
                [
                    ("id", "!=", booking.id),
                    ("machine_id", "=", machine.id),
                    ("method_id", "=", booking.method_id.id),
                    ("status", "in", OPEN_STATUSES),
                    ("starts_at", "=", start),
                    ("ends_at", "=", start + length),
                ]
            )
            if machine
            else 0
        )
        if sharing:
            capacity = bookings._capacity(machine, way)
            return (
                VERDICT_JOINS,
                self.env._(
                    "The sample joins the run already booked at that time: %(samples)s of %(capacity)s places taken.",
                    samples=sharing + 1,
                    capacity=capacity,
                ),
                None,
            )
        return VERDICT_FREE, self.env._("The slot is free."), None

    def _busy_reason(self, free_from, machine, person, rooms):
        """Which resource is not free at the start: the tester, the machine or a room."""
        empty_machine = self.env[MODEL_MACHINE].browse()
        empty_person = self.env[MODEL_PERSON].browse()
        if machine and free_from(machine, empty_person) != free_from(empty_machine, empty_person):
            return self.env._("%s is taken at that time.", machine.display_name)
        if free_from(empty_machine, person) != free_from(empty_machine, empty_person):
            return self.env._("%s is not working or is busy at that time.", person.display_name)
        if rooms:
            return self.env._("A room the method needs is taken at that time.")
        return self.env._("The resources are not free at that time.")

    def _preview_lanes(self, booking, machine, person, start, end):
        """The bookings of the machine and of the tester between start and end, other than the one being booked."""
        model = self.env[MODEL_MACHINE_BOOKING]
        lanes = []
        for kind, record, field in (("machine", machine, "machine_id"), ("person", person, "person_id")):
            if not record:
                continue
            found = model.sudo().search(
                Domain(field, "=", record.id)
                & Domain("id", "!=", booking.id)
                & Domain("status", "in", OPEN_STATUSES)
                & Domain("starts_at", "<", end)
                & Domain("ends_at", ">", start)
            )
            readable = set(model.search(Domain("id", "in", found.ids)).ids) if found else set()
            items = []
            for other in found:
                item = {
                    "id": other.id,
                    "start": _string(other.starts_at),
                    "end": _string(other.ends_at),
                    "status": other.status,
                    "shared": kind == "machine" and other.method_id == booking.method_id,
                    "label": "",
                }
                if other.id in readable:
                    item["label"] = other.display_name
                items.append(item)
            downtimes = (
                [
                    {
                        "start": _string(max(service.downtime_start, start)),
                        "end": _string(min(service.downtime_end, end)),
                    }
                    for service in record._downtimes(start, end)
                ]
                if kind == "machine"
                else []
            )
            lanes.append({"kind": kind, "name": record.display_name, "items": items, "downtimes": downtimes})
        return lanes
