from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LOCATION_UNAVAILABILITY,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_MAIL_MESSAGE,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_MACHINE_BOOKING_RETURNED,
    EVENT_TEST_RESULT_INTERRUPTED,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import SIMULATION_PRELOAD_CONTEXT, SimulationPreload
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingInterruptionsBase
else:
    MachineBookingInterruptionsBase = object


# Lịch Đặt Máy: leave, an unavailable room and a machine failure interrupt bookings; a retest keeps its method.
class MachineBookingInterruptions(models.Model, MachineBookingInterruptionsBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.constrains("status", "machine_id", "method_id")
    def _check_retest_machine(self):
        links = self.env[MODEL_MACHINE_METHOD].sudo()
        for booking in self.filtered(lambda booking: booking.status == "scheduled" and bool(booking.machine_id)):
            earlier = booking.sudo().sample_test_id.result_ids.booking_id - booking
            if earlier and (
                booking.method_id not in earlier.method_id
                or not links.search_count(
                    [("machine_id", "=", booking.machine_id.id), ("method_id", "=", booking.method_id.id)], limit=1
                )
            ):
                raise ValidationError(
                    self.env._(
                        "A retest of %(booking)s runs by %(method)s, only on a machine linked to it.",
                        booking=booking.display_name,
                        method=earlier.method_id[:1].display_name,
                    )
                )

    @api.model
    def _room_closures(self, rooms):
        loc_ids = {step.location_id.id for step, _offset, _length in rooms}
        raw_preload = self.env.context.get(SIMULATION_PRELOAD_CONTEXT)
        if isinstance(raw_preload, SimulationPreload):
            return [closure for closure in raw_preload.closures if closure.location_id.id in loc_ids]
        return (
            self.env[MODEL_LOCATION_UNAVAILABILITY]
            .sudo()
            .search([("location_id", "in", list(loc_ids)), ("ends_at", ">", fields.Datetime.now())])
        )

    @api.model
    def _free_slot(
        self,
        machine,
        length,
        person,
        not_after,
        not_before=None,
        ignore=None,
        working=None,
        rooms=(),
        way=None,
        sample=None,
        planned=None,
    ):
        """The free slot, with the room of each step usable for the step's time."""
        if not rooms:
            return super()._free_slot(
                machine, length, person, not_after, not_before, ignore, working, rooms, way, sample, planned
            )
        closures = self._room_closures(rooms)
        while True:
            start = super()._free_slot(
                machine, length, person, not_after, not_before, ignore, working, rooms, way, sample, planned
            )
            if not start:
                return start
            ends = [
                closure.ends_at - offset
                for step, offset, step_length in rooms
                for closure in closures
                if closure.location_id == step.location_id
                and closure.starts_at
                and closure.ends_at
                and closure.starts_at < start + offset + step_length
                and closure.ends_at > start + offset
            ]
            if not ends:
                return start
            not_before = max(ends)

    @api.model
    def _requeue(self, machines):
        """Also end the measurements in progress on a machine that can no longer finish them: it broke down or lost
        its calibration."""
        result = super()._requeue(machines)
        self.sudo().search([("machine_id", "in", machines.ids), ("status", "=", "in_progress")]).filtered(
            lambda booking: bool(booking.ends_at and booking.ends_at > booking.machine_id._usable_until())
        )._interrupt()
        return result

    def _interrupt(self):
        """End each measurement with an interrupted result, which keeps the data recorded so far for the head of
        department to assess, and tell its tester and head."""
        for booking in self:
            # A draft the tester already entered in this booking holds the data recorded so far.
            result = booking.sudo().sample_test_id.result_ids.filtered(
                lambda result, booking=booking: result.booking_id == booking and result.status == STATE_NONE
            )[:1]
            if result:
                result.is_interrupted = True
            else:
                vals = {"sample_test_id": booking.sample_test_id.id, "is_interrupted": True}
                if booking.person_id.user_id:
                    vals["entered_by_id"] = booking.person_id.user_id.id
                result = self.env[MODEL_TEST_RESULT].sudo().create(vals)
            booking._set({"status": "done"})
            result._open_assessment_task()
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_TEST_RESULT_INTERRUPTED,
                result,
                f"test_result:{result.id}:interrupted",
                lambda env, booking=booking: env._(
                    "%(machine)s stopped during %(booking)s, so its measurement ended. Record the data measured so "
                    "far on the interrupted result, which the head of department assesses as usable, needing a retest "
                    "or needing more sample.",
                    machine=booking.machine_id.with_context(lang=env.lang).display_name,
                    booking=booking.with_context(lang=env.lang).display_name,
                ),
                subject=result._email_reference(),
                partners=booking.person_id.user_id.partner_id | booking.department_id.manager_id.user_id.partner_id,
            )
        if self:
            self._plan(self.sudo().department_id)

    def _return_to_plan(self, reason):
        """Return the scheduled bookings to their department's plan for a new slot, and tell the head of each one's
        department why; nobody else is assigned. ``reason`` writes why in the language and time zone of the environment
        it is given."""
        if not self:
            return
        starts = {booking: start for booking in self if isinstance(start := booking.starts_at, datetime)}
        self._set({"status": "proposed", "starts_at": False, "ends_at": False})
        self._plan(self.sudo().department_id)
        for booking in self:

            def body(env, booking=booking):
                text = env._(
                    "%(booking)s, planned from %(start)s, went back to the plan. %(reason)s",
                    booking=booking.with_context(lang=env.lang).display_name,
                    start=notice_datetime(env, starts[booking]),
                    reason=reason(env),
                )
                planned = booking.starts_at
                return (
                    text
                    + " "
                    + (
                        env._("It is now planned from %s.", notice_datetime(env, planned))
                        if isinstance(planned, datetime)
                        else env._("No free slot finishes it by its due date.")
                    )
                )

            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_MACHINE_BOOKING_RETURNED,
                booking,
                f"machine_booking:{booking.id}:{starts[booking]}:returned",
                body,
                subject=booking.display_name,
                partners=booking.department_id.manager_id.user_id.partner_id,
            )
