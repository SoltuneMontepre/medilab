from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_APPROVED
from odoo.addons.sol_laboratory.models.testing.machine_booking import ACTIVE_STATUSES, _rooms_end
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingApprovalBase
else:
    MachineBookingApprovalBase = object


# Lịch Đặt Máy: the head of department approves a feasible proposed booking, which reserves it.
class MachineBookingApproval(models.Model, MachineBookingApprovalBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # The person who reserved the booking; empty when the plan reserved it.
        booked_by_id = fields.Many2one(MODEL_PERSON, string="Booked By", readonly=True, copy=False)
        # When the booking was reserved; a slot the plan only proposed and dropped has none.
        reserved_at = fields.Datetime(string="Reserved At", readonly=True, copy=False, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        # Scheduling creates its bookings as superuser; nobody else makes one that is not proposed.
        if not self.env.su and any(vals.get("status", "proposed") != "proposed" for vals in vals_list):
            raise UserError(self._approval_required())
        return super().create(vals_list)

    def write(self, vals):
        # A booking changes status through its actions, which check what the change needs.
        if not self.env.su and "status" in vals:
            raise UserError(self._approval_required())
        return super().write(vals)

    def _approval_required(self):
        return self.env._("A booking is reserved only when the head of the department approves it.")

    def _proposed_slot_is_available(self):
        self.ensure_one()
        start, end = self.starts_at, self.ends_at
        if not start or not end:
            return False
        test = self.sudo().sample_test_id
        way = self._proposed_way()
        planned = self.sudo().search(
            [
                ("department_id", "=", self.sudo().department_id.id),
                ("status", "=", "proposed"),
                ("id", "!=", self.id),
                ("starts_at", "!=", False),
            ]
        )
        return self._fits(
            self.machine_id,
            end - start,
            self.person_id,
            start,
            rooms=self._room_steps(way),
            way=way,
            sample=test.sample_id,
            ignore=self,
            planned=planned,
        )

    def action_approve(self):
        """Approve a proposed slot when its tester, machine and rooms are still free, then tell the tester."""
        self._check_permission("edit")
        for booking in self:
            if booking.status != "proposed":
                raise UserError(self.env._("Only a proposed booking can be approved."))
            if not booking.person_id:
                raise UserError(self.env._("Assign %s to a tester before approving its booking.", booking.display_name))
            start, end = booking.starts_at, booking.ends_at
            if not start or not end:
                raise UserError(self.env._("No machine can finish %s before its due date.", booking.display_name))
            test = booking.sudo().sample_test_id
            test._check_bookable()
            self.env[MODEL_PARAMETER_AUTHORIZATION]._check_authorized(booking.person_id, test.parameter_id)
            if test.booking_ids.filtered(lambda other: other.status in ACTIVE_STATUSES):
                raise UserError(self.env._("%s is already holding a machine.", test.display_name))
            way = booking._proposed_way()
            if not way:
                raise UserError(
                    self.env._(
                        "No way of testing of %(booking)s uses %(method)s; open the plan again for its new slot.",
                        booking=booking.display_name,
                        method=booking.sudo().method_id.display_name,
                    )
                )
            if booking._method_length(booking.machine_id, way) != end - start:
                raise UserError(
                    self.env._(
                        "The slot of %s does not match its testing method on that machine; open the plan again for its "
                        "new slot.",
                        booking.display_name,
                    )
                )
            if test.due_date and max(end, start + _rooms_end(booking._room_steps(way))) > test.due_date:
                raise UserError(self.env._("No machine can finish %s before its due date.", booking.display_name))
            if test.parameter_method_id != way:
                # The way's steps give the rooms the booking books.
                test.parameter_method_id = way
            if not booking._proposed_slot_is_available():
                raise UserError(
                    self.env._(
                        "The slot of %s was taken meanwhile; open the plan again for its new slot.",
                        booking.display_name,
                    )
                )
            booking._set(
                {
                    "status": "scheduled",
                    "is_pinned": False,
                    "previous_start": False,
                    "booked_by_id": self._booked_by().id,
                    "reserved_at": fields.Datetime.now(),
                }
            )
        self._notify_approved()

    def _booked_by(self):
        """Who reserves the booking: the person who booked it, or nobody when the plan did."""
        if self.env.context.get("planned_reservation"):
            return self.env[MODEL_PERSON]
        booked_by = self.env.context.get("booked_by")
        if booked_by:
            return self.env[MODEL_PERSON].browse(booked_by)
        return self.env[MODEL_PERSON] if self.env.su else self.env[MODEL_PERSON]._current()

    def _notify_approved(self):
        """Tell each booking's tester that the head approved it, unless the tester approved it themselves."""
        stamp = fields.Datetime.to_string(fields.Datetime.now())
        for booking in self.sudo():
            tester, start = booking.person_id.user_id, booking.starts_at
            if not tester or not start or tester == self.env.user:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_MACHINE_BOOKING_APPROVED,
                booking,
                f"machine_booking:{booking.id}:{tester.id}:{stamp}:approved",
                lambda env, booking=booking, start=start: env._(
                    "The booking of %(booking)s is approved: it starts at %(start)s.",
                    booking=booking.display_name,
                    start=notice_datetime(env, start),
                ),
                subject=booking.display_name,
                partners=tester.partner_id,
            )
