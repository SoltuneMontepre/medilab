import hashlib
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.jobs import MACHINE_BOOKINGS_COMBINE_RUNS_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PLAN_REVISION,
    MODEL_PLAN_REVISION_MOVE,
    MODEL_SCHEDULED_JOB,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingCombineBase
else:
    MachineBookingCombineBase = object

# Runs from this long after the calculation are combined, so that a run about to start stays.
COMBINE_FROM = timedelta(hours=1)
# How far ahead runs are combined.
COMBINE_DAYS = 14
# The most bookings one combination moves; the next calculation goes on from its result.
COMBINE_MOVE_LIMIT = 200


# Lịch Đặt Máy: a recalculation proposes moving whole runs into other runs of their method, so the machine starts fewer
# times.
class MachineBookingCombine(models.Model, MachineBookingCombineBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.model
    def _combine_state(self, department):
        """What a combination of the department's runs depends on, as a short key: its scheduled bookings that have not
        started, with their machine, interval, tester and pin, and the combinations its heads rejected."""
        bookings = self.sudo().search_fetch(
            [
                ("status", "=", "scheduled"),
                ("department_id", "=", department.id),
                ("starts_at", ">", fields.Datetime.now()),
            ],
            ["machine_id", "starts_at", "ends_at", "person_id", "is_pinned"],
            order="id",
        )
        rejected = (
            self.env[MODEL_PLAN_REVISION]
            .sudo()
            .search(
                [("department_id", "=", department.id), ("kind", "=", "combine"), ("status", "=", "rejected")],
                order="id desc",
                limit=1,
            )
        )
        state: list[tuple[object, ...]] = [
            (
                booking.id,
                booking.machine_id.id,
                str(booking.starts_at),
                str(booking.ends_at),
                booking.person_id.id,
                booking.is_pinned,
            )
            for booking in bookings
        ]
        state.append(("rejected", rejected.id))
        return hashlib.sha256(repr(state).encode()).hexdigest()[:16]

    @api.model
    def _queue_combining(self, department):
        """Queue the calculation that combines the department's runs, once for each state of its scheduled bookings."""
        jobs = self.env[MODEL_SCHEDULED_JOB].sudo()
        job = jobs.search([("key", "=", MACHINE_BOOKINGS_COMBINE_RUNS_JOB)], limit=1)
        # While the module installs, its data may not hold the job yet.
        if not job:
            return
        state = self._combine_state(department)
        jobs.queue(
            MACHINE_BOOKINGS_COMBINE_RUNS_JOB,
            f"combine:{department.id}:{state}",
            department,
            {"department_id": department.id, "state": state},
        )
        job.cron_id._trigger()

    @api.model
    def _propose_combined_runs(self, department):
        """Propose the department's revision that combines runs, or drop an open one that no longer holds. Nothing is
        combined while a revision for urgent work or a push-back is open."""
        revisions = self.env[MODEL_PLAN_REVISION].sudo()
        urgent = revisions.search_count(
            [
                ("department_id", "=", department.id),
                ("status", "=", "proposed"),
                ("kind", "in", ("urgent", "push_back")),
            ],
            limit=1,
        )
        if urgent:
            return
        rows, saved, continues = self._combined_runs(department)
        reason = self.env._("Combines runs of the same method, so the machines start %s times fewer.", saved)
        if continues:
            reason += " " + self.env._("The calculation goes on once this revision is decided.")
        revisions._renew(department, rows, reason, kind="combine", values={"runs_saved": saved, "continues": continues})

    @api.model
    def _combined_runs(self, department, limit=None):
        """Move whole runs of the department into other runs of their method, as (moves, runs saved, whether the limit
        stopped it), a move being (booking, slot, "proposed") and a slot (way, machine, start, length). Nothing is
        written.

        A run is the scheduled bookings sharing a machine, method and interval, from an hour from now to 14 days ahead.
        The run with the fewest samples goes first, then the later one, then the one created first. It moves into
        another run of its method when every booking of it fits there, with its tester, rooms and machine, by its
        internal due date and with a place for its sample; the earliest such run takes it. The calculation starts again
        after each run that moves, until none does or the limit is reached."""
        limit = limit or COMBINE_MOVE_LIMIT
        now = fields.Datetime.now()
        start_from, until = now + COMBINE_FROM, now + timedelta(days=COMBINE_DAYS)
        bookings = self.sudo().search(
            [
                ("status", "=", "scheduled"),
                ("machine_id", "!=", False),
                ("starts_at", ">=", start_from),
                ("starts_at", "<=", until),
            ],
            order="id",
        )
        kept = self._rejected_combinations(department)
        position = {}
        for booking in bookings:
            start, end = booking.starts_at, booking.ends_at
            if isinstance(start, datetime) and isinstance(end, datetime):
                position[booking] = (booking.machine_id, start, end)
        bookings = bookings.filtered(lambda booking: booking in position)
        saved, moved_count, stopped = 0, 0, False
        while True:
            runs = {}
            for booking, (machine, start, end) in position.items():
                runs.setdefault((machine, booking.method_id, start, end), []).append(booking)
            sources = [
                (key, members)
                for key, members in runs.items()
                if all(
                    member.department_id == department and not member.is_pinned and member not in kept
                    for member in members
                )
            ]
            sources.sort(
                key=lambda item: (
                    len({member.sample_test_id.sample_id for member in item[1]}),
                    -item[0][2].timestamp(),
                    min(member.id for member in item[1]),
                )
            )
            progressed = False
            for key, members in sources:
                target = self._combine_target(department, key, members, runs, position, bookings, kept)
                if not target:
                    continue
                if moved_count + len(members) > limit:
                    stopped = True
                    break
                machine, start, end = target
                for member in members:
                    position[member] = (machine, start, end)
                saved += 1
                moved_count += len(members)
                progressed = True
                break
            if not progressed or stopped:
                break
        rows = []
        for booking in bookings:
            machine, start, end = position[booking]
            if (machine, start, end) != (booking.machine_id, booking.starts_at, booking.ends_at):
                rows.append((booking, (booking._proposed_way(), machine, start, end - start), "proposed"))
        return rows, saved, stopped

    @api.model
    def _combine_target(self, department, key, members, runs, position, bookings, kept):
        """The interval, (machine, start, end), of the earliest other run of the method that every booking of the run
        fits in; None when there is none. A run of a rejected combination is no destination either."""
        _machine, method, _start, _end = key
        samples = {member.sample_test_id.sample_id for member in members}
        moved = [
            booking
            for booking in bookings
            if position[booking] != (booking.machine_id, booking.starts_at, booking.ends_at)
        ]
        candidates = sorted(
            (
                (other_key, other)
                for other_key, other in runs.items()
                if other_key != key
                and other_key[1] == method
                and all(member.department_id == department and member not in kept for member in other)
            ),
            key=lambda item: (item[0][2], item[0][0].id),
        )
        for (machine, _method, start, end), other in candidates:
            way = members[0]._proposed_way()
            capacity = self._capacity(machine, way)
            if len(samples | {booking.sample_test_id.sample_id for booking in other}) > capacity:
                continue
            ignore = self.browse().union((*members, *moved))
            planned = self.browse()
            for booking in moved:
                if booking not in members:
                    machine_now, start_now, end_now = position[booking]
                    planned |= self.new(booking._simulation_values(machine_now, booking.method_id, start_now, end_now))
            fits = True
            for member in members:
                member_way = member._proposed_way()
                due = member.sample_test_id.due_date
                if due and self._slot_finish((member_way, machine, start, end - start)) > due:
                    fits = False
                    break
                if not self._fits(
                    machine,
                    end - start,
                    member.person_id,
                    start,
                    rooms=self._room_steps(member_way),
                    way=member_way,
                    sample=member.sample_test_id.sample_id,
                    ignore=ignore,
                    planned=planned,
                ):
                    fits = False
                    break
                planned |= self.new(member._simulation_values(machine, method, start, end))
            if fits:
                return machine, start, end
        return None

    @api.model
    def _rejected_combinations(self, department):
        """The bookings of the runs a rejected combination of the department would have combined, while the bookings it
        would have moved still stand where they were, so the same runs are not proposed again."""
        moves = (
            self.env[MODEL_PLAN_REVISION_MOVE]
            .sudo()
            .search(
                [
                    ("revision_id.department_id", "=", department.id),
                    ("revision_id.kind", "=", "combine"),
                    ("revision_id.status", "=", "rejected"),
                ]
            )
        )
        standing = moves.filtered(
            lambda move: (
                (move.booking_id.machine_id, move.booking_id.starts_at)
                == (move.previous_machine_id, move.previous_starts_at)
            )
        )
        destinations = self.browse()
        for move in standing:
            destinations |= self.sudo().search(
                [
                    ("status", "=", "scheduled"),
                    ("machine_id", "=", move.machine_id.id),
                    ("starts_at", "=", move.starts_at),
                ]
            )
        return standing.booking_id | destinations
