from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MAIL_MESSAGE
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_PROPOSAL_MOVED
from odoo.addons.sol_laboratory.models.testing.machine_booking import OPEN_STATUSES, _rooms_end, _slot_length
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingPlacementBase
else:
    MachineBookingPlacementBase = object


# Lịch Đặt Máy: the one rule by which the plan, the order's simulation, approvals and plan revisions place work.
class MachineBookingPlacement(models.Model, MachineBookingPlacementBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.model
    def _choose_slot(
        self,
        options,
        people,
        not_after,
        not_before=None,
        sample=None,
        planned=None,
        ignore=None,
        working=None,
        join_by=None,
    ):
        """The slot that finishes first among the options, each (way, machine, minutes, rooms), and the people, as
        (way, machine, person, start, length); None when none has a free slot by not_after. A tie goes to the option
        listed first, the machine created first, and then to the person listed first. working gives the working
        intervals of a person by id when the caller has them. With join_by, a run the sample can join that finishes
        by join_by comes first."""
        if join_by is not None:
            joined = self._join_slot(options, people, join_by, not_before, sample, planned, ignore)
            if joined:
                return joined
        best, best_end = None, None
        for way, machine, minutes, rooms in options:
            length = _slot_length(minutes)
            for person in people:
                start = self._free_slot(
                    machine,
                    length,
                    person,
                    not_after,
                    not_before=not_before,
                    ignore=ignore,
                    working=(working or {}).get(person.id),
                    rooms=rooms,
                    way=way,
                    sample=sample,
                    planned=planned,
                )
                if start and (best_end is None or start + length < best_end):
                    best, best_end = (way, machine, person, start, length), start + length
        return best

    @api.model
    def _join_slot(self, options, people, due, not_before=None, sample=None, planned=None, ignore=None):
        """The not-started interval of an option's machine and method with a place for the sample that finishes first
        by due, its steps in a location included, as (way, machine, person, start, length); None when there is none. A
        tie goes to the option listed first and then to the person listed first."""
        now = fields.Datetime.now()
        after = max(now, not_before) if not_before else now
        candidates = []
        for index, (way, machine, minutes, rooms) in enumerate(options):
            if not machine or not way:
                continue
            length = _slot_length(minutes)
            capacity = self._interval_capacity(machine, way)
            for start, samples in self._open_intervals(machine, way.method_id, length, after, planned, ignore):
                has_place = (bool(sample) and sample in samples) or len(samples) < capacity
                if has_place and start + max(length, _rooms_end(rooms)) <= due:
                    candidates.append((start + length, index, start, way, machine, length, rooms))
        for _end, _index, start, way, machine, length, rooms in sorted(candidates, key=lambda item: item[:3]):
            for person in people:
                if self._fits(
                    machine, length, person, start, rooms=rooms, way=way, sample=sample, ignore=ignore, planned=planned
                ):
                    return way, machine, person, start, length
        return None

    @api.model
    def _interval_capacity(self, machine, way):
        """How many samples an interval of the way's method on the machine holds."""
        preload = self._get_simulation_preload()
        if preload is not None:
            return preload.capacities.get((machine.id, way.method_id.id), 1)
        return self._capacity(machine, way)

    @api.model
    def _open_intervals(self, machine, method, length, after, planned=None, ignore=None):
        """The intervals of the method and slot length on the machine, reserved or planned, that start after the
        moment, as (start, the samples they hold), in start order."""
        ignore_ids = set(ignore.ids) if ignore else set()
        preload = self._get_simulation_preload()
        if preload is not None:
            bookings = [booking for booking in preload.busy if booking.id not in ignore_ids]
            bookings += [booking for booking, _start, _end in preload.unsaved_planned]
        else:
            bookings = list(
                self.sudo().search_fetch(
                    [
                        ("machine_id", "=", machine.id),
                        ("method_id", "=", method.id),
                        ("status", "=", "scheduled"),
                        ("starts_at", ">", after),
                        ("id", "not in", list(ignore_ids)),
                    ],
                    ["starts_at", "ends_at", "machine_id", "method_id", "status", "sample_test_id"],
                )
            )
        bookings += list(planned or self.browse())
        intervals, seen = {}, set()
        for booking in bookings:
            start, end = booking.starts_at, booking.ends_at
            if (
                booking in seen
                or booking.status not in ("proposed", "scheduled")
                or booking.machine_id != machine
                or booking.method_id != method
                or not isinstance(start, datetime)
                or not isinstance(end, datetime)
                or start <= after
                or end - start != length
            ):
                continue
            seen.add(booking)
            intervals.setdefault(start, set()).add(booking.sample_test_id.sample_id)
        return sorted(intervals.items(), key=lambda item: item[0])

    def _planned_finish(self) -> datetime | None:
        """When the booking is done with every resource: the end of its slot or of its last step in a location,
        whichever is later; None without a slot."""
        self.ensure_one()
        start, end = self.starts_at, self.ends_at
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            return None
        way = self._proposed_way() if self.status == "proposed" else self.sudo().sample_test_id.parameter_method_id
        return max(end, start + _rooms_end(self._room_steps(way)))

    @api.model
    def _slot_finish(self, slot):
        """The planned finish of a slot (way, machine, start, length) as the scheduler finds it."""
        way, _machine, start, length = slot
        return start + max(length, _rooms_end(self._room_steps(way)))

    @api.model
    def _fits(self, machine, length, person, start, rooms=(), way=None, sample=None, ignore=None, planned=None):
        """True when the slot from start is free for the person on the machine, with its rooms, as the plan would place
        it: the earliest free slot from start is start itself."""
        return start == self._free_slot(
            machine,
            length,
            person,
            start + max(length, _rooms_end(rooms)),
            start,
            ignore,
            rooms=rooms,
            way=way,
            sample=sample,
            planned=planned,
        )

    def _run_samples(self):
        """The samples of the bookings proposed or reserved in the booking's interval, its own included."""
        self.ensure_one()
        booking = self.sudo()
        if not booking.starts_at or not booking.machine_id:
            return booking.sample_test_id.sample_id
        sharing = booking.search(
            [
                ("status", "in", OPEN_STATUSES),
                ("machine_id", "=", booking.machine_id.id),
                ("method_id", "=", booking.method_id.id),
                ("starts_at", "=", booking.starts_at),
                ("ends_at", "=", booking.ends_at),
            ]
        )
        return sharing.sample_test_id.sample_id | booking.sample_test_id.sample_id

    def _notify_proposal_moved(self):
        """Tell the tester of each proposed booking the plan moved where its slot moved to, once for each new start."""
        for booking in self.sudo():
            tester = booking.person_id.user_id
            start, previous = booking.starts_at, booking.previous_start
            if not tester or not start or not previous:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_MACHINE_BOOKING_PROPOSAL_MOVED,
                booking,
                f"machine_booking:{booking.id}:{fields.Datetime.to_string(start)}:proposal_moved",
                lambda env, booking=booking, previous=previous, start=start: env._(
                    "The proposed slot of %(booking)s moved from %(old)s to %(new)s.",
                    booking=booking.display_name,
                    old=notice_datetime(env, previous),
                    new=notice_datetime(env, start),
                ),
                subject=booking.display_name,
                partners=tester.partner_id,
            )
