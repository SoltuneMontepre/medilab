from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_MOVED
from odoo.addons.sol_laboratory.constants.scheduling import CALENDAR_SYNC_CONTEXT, CALENDAR_SYNC_TOKEN
from odoo.addons.sol_laboratory.models.testing.machine_booking import ACTIVE_STATUSES, _rooms_end, _round_up
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingPullBase
else:
    MachineBookingPullBase = object


# Lịch Đặt Máy: a measurement finished early frees its rooms, and the Lab Head pulls a scheduled booking or a whole
# shared run that has not started into the time it frees.
class MachineBookingPull(models.Model, MachineBookingPullBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # When the result was submitted or the measurement marked finished, which freed the machine; empty until then.
        finished_at = fields.Datetime(string="Finished At", readonly=True, copy=False)

    def write(self, vals):
        if vals.get("status") == "done" and "finished_at" not in vals:
            vals = {**vals, "finished_at": fields.Datetime.now()}
        return super().write(vals)

    def _sync_room_events(self):
        super()._sync_room_events()
        if self.status == "done":
            self._release_rooms()

    def _sync_schedule(self):
        synced = super()._sync_schedule()
        for booking in self.sudo().filtered(lambda booking: booking.status == "done"):
            booking._release_event()
        return synced

    def _release_event(self):
        """Drop the tester's event of a booking whose measurement finished before its slot began, such as one whose
        result was entered early: it never ran in that slot."""
        event = self.calendar_event_id.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN})
        finished = self.finished_at
        if event and finished and event.start and event.start > finished:
            self._set({"calendar_event_id": False})
            event.unlink()

    def _release_rooms(self):
        """Free the rooms the booking's interval reserved after its measurements finished, once none of its bookings
        runs: a step running then ends at the finish and a later step is dropped."""
        run = self | self._interval_mates()
        if any(booking.status in ACTIVE_STATUSES for booking in run):
            return
        finished = max(run.filtered("finished_at").mapped("finished_at"), default=None)
        if not finished:
            return
        events = run.sudo().room_event_ids.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN})
        events.filtered(lambda event: bool(event.start) and event.start >= finished).unlink()
        events.exists().filtered(lambda event: bool(event.stop) and event.stop > finished).write({"stop": finished})

    # Pulling a run earlier

    def _check_may_pull(self):
        if not self._is_lab_head():
            raise AccessError(self.env._("Only the Lab Head moves a scheduled booking or run on the planning board."))

    def _pull_run(self):
        """The run of the bookings: they and every booking sharing their interval. Refused unless they are one run of
        scheduled bookings that have not started."""
        bookings = self.sudo().exists()
        if not bookings:
            raise UserError(self.env._("Choose a scheduled booking to move."))
        run = bookings[0] | bookings[0]._sharing()
        if bookings - run:
            raise UserError(self.env._("The bookings moved together must share one run."))
        now = fields.Datetime.now()
        for booking in run:
            if booking.status != "scheduled" or not booking.starts_at or booking.starts_at <= now:
                raise UserError(
                    self.env._(
                        "%s has started or is not scheduled; only a booking that has not started moves.",
                        booking.display_name,
                    )
                )
        return run

    def _lock_pull(self, machine):
        """Lock the machine, then the run's testers, in a fixed order, as a reservation does, so that a concurrent
        reservation of one of them waits and is checked again."""
        for table, ids in (
            (self.env[MODEL_MACHINE]._table, machine.ids),
            (self.env[MODEL_PERSON]._table, self.person_id.ids),
        ):
            if ids:
                self.env.cr.execute(
                    SQL(
                        "UPDATE %s SET write_date = write_date WHERE id IN %s",
                        SQL.identifier(table),
                        tuple(sorted(ids)),
                    )
                )

    def _pull_slot(self, machine, start):
        """The end of the run moved to start on the machine and the bookings of the run it joins there. Refused, naming
        the reason, unless the run moves earlier onto a machine linked to its method and fit to use, with places for
        all its samples, and every tester and room of its bookings is free then."""
        first = self[:1]
        if not machine:
            raise UserError(self.env._("Choose a machine for %s.", first.display_name))
        way = first.sample_test_id.parameter_method_id
        length = first._method_length(machine, way)
        if not length:
            raise UserError(
                self.env._(
                    "%(machine)s is not linked to %(method)s, the method of %(booking)s.",
                    machine=machine.display_name,
                    method=first.method_id.display_name,
                    booking=first.display_name,
                )
            )
        if start <= fields.Datetime.now():
            raise UserError(self.env._("Choose a start that has not passed."))
        if start >= first.starts_at:
            raise UserError(
                self.env._(
                    "%s moves only to an earlier start; a plan revision moves it later.",
                    first.display_name,
                )
            )
        end = start + length
        refusal = self._machine_refusal(machine, start, end)
        if refusal:
            raise UserError(refusal)
        joined = self.search(
            [
                ("id", "not in", self.ids),
                ("machine_id", "=", machine.id),
                ("method_id", "=", first.method_id.id),
                ("status", "=", "scheduled"),
                ("starts_at", "=", start),
                ("ends_at", "=", end),
            ]
        )
        capacity = self._capacity(machine, way)
        if len((self | joined).sample_test_id.sample_id) > capacity:
            raise UserError(
                self.env._(
                    "The interval of %(booking)s is full: it holds %(capacity)s samples.",
                    booking=first.display_name,
                    capacity=capacity,
                )
            )
        for booking in self:
            booking_way = booking.sample_test_id.parameter_method_id
            rooms = self._room_steps(booking_way)
            until = start + max(length, _rooms_end(rooms))
            sample = booking.sample_test_id.sample_id
            booking._check_free(
                start,
                booking._slot_availability(
                    start, length, until, rooms, booking_way, sample, machine=machine, ignore=self
                ),
            )
        return end, joined

    def action_pull_run(self, machine_id, start):
        """The Lab Head moves the bookings' run to an earlier start on a machine linked to its method, such as into the
        time a measurement finished early freed: every booking of the run moves together and stays pinned there, or
        none moves. Their testers are told."""
        self._check_may_pull()
        run = self._pull_run()
        machine = self.env[MODEL_MACHINE].sudo().browse(int(machine_id)).exists()
        start = _round_up(fields.Datetime.to_datetime(start))
        run._lock_pull(machine)
        end, _joined = run._pull_slot(machine, start)
        previous = {booking.id: booking.starts_at for booking in run}
        # The bookings leave their interval before taking the new one, which may overlap it.
        run._set({"status": "proposed", "starts_at": False, "ends_at": False})
        run._set(
            {
                "machine_id": machine.id,
                "starts_at": start,
                "ends_at": end,
                "status": "scheduled",
                "is_pinned": True,
                "requested_start": False,
                "requested_machine_id": False,
                "move_reason": False,
            }
        )
        self._plan(run.department_id)
        run._notify_pulled(previous)
        return True

    def preview_pull_run(self, machine_id, start):
        """What moving the bookings' run to start on the machine gives, as the planning board shows it while the Lab Head
        drags it: free, joining a run, ending after a due date or why it is refused. Writes nothing."""
        self._check_may_pull()
        machine = self.env[MODEL_MACHINE].sudo().browse(int(machine_id)).exists()
        start = _round_up(fields.Datetime.to_datetime(start))
        try:
            run = self._pull_run()
            end, joined = run._pull_slot(machine, start)
        except UserError as refusal:
            return {"tone": "bad", "verdict": refusal.args[0]}
        late = run.filtered(
            lambda booking: (
                bool(booking.due_date)
                and start + max(end - start, _rooms_end(self._room_steps(booking.sample_test_id.parameter_method_id)))
                > booking.due_date
            )
        )
        verdicts = []
        if joined:
            verdicts.append(
                self.env._(
                    "Joins the run: %(samples)s of %(capacity)s samples",
                    samples=len((run | joined).sample_test_id.sample_id),
                    capacity=self._capacity(machine, run[:1].sample_test_id.parameter_method_id),
                )
            )
        if late:
            verdicts.append(self.env._("Ends after its due date"))
        return {"tone": "warn" if late else "ok", "verdict": " · ".join(verdicts) or self.env._("Free")}

    def _notify_pulled(self, previous):
        """Tell the tester of each moved booking where it moved to."""
        stamp = fields.Datetime.to_string(fields.Datetime.now())
        for booking in self.sudo():
            tester = booking.person_id.user_id
            if not tester or tester == self.env.user:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_MACHINE_BOOKING_MOVED,
                booking,
                f"machine_booking:{booking.id}:{tester.id}:{stamp}:moved",
                lambda env, booking=booking, old=previous[booking.id]: env._(
                    "%(booking)s moved from %(old)s to %(new)s.",
                    booking=booking.display_name,
                    old=notice_datetime(env, old),
                    new=notice_datetime(env, booking.starts_at),
                ),
                subject=booking.display_name,
                partners=tester.partner_id,
            )
