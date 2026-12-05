from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_datetime

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_MOVE_DECIDED
from odoo.addons.sol_laboratory.models.testing.machine_booking import _round_up

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingMoveRequestBase
else:
    MachineBookingMoveRequestBase = object


class _NeedsApproval(Exception):
    """The tester's new slot is free but only the head may reserve it."""


# Lịch Đặt Máy: a tester asks to move their reserved booking and keeps its slot until the head decides.
class MachineBookingMoveRequest(models.Model, MachineBookingMoveRequestBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # Start of the slot the tester asks to move the reserved booking to; empty when nothing is asked.
        requested_start = fields.Datetime(string="Requested Start", readonly=True, copy=False)
        # Machine of that slot.
        requested_machine_id = fields.Many2one(MODEL_MACHINE, string="Requested Machine", readonly=True, copy=False)
        # True while the move waits for the head: the booking is still reserved where it was.
        has_move_request = fields.Boolean(compute="_compute_has_move_request")

    @api.depends("requested_start", "status")
    def _compute_has_move_request(self):
        for booking in self:
            booking.has_move_request = bool(booking.requested_start) and booking.status == "scheduled"

    def _move_reserved(self, start, machine):
        """Move the tester's reserved booking. A slot they may reserve moves it at once; one only the head may reserve,
        such as one ending after the due date, is asked for, and the booking keeps its slot until the head decides. A
        slot that is not free is refused."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                self._set({"status": "proposed", "requested_start": False, "requested_machine_id": False})
                self._propose(start, machine)
                try:
                    self.sudo().with_context(booked_by=self.env[MODEL_PERSON]._current().id).action_approve()
                except UserError as error:
                    raise _NeedsApproval from error
        except _NeedsApproval:
            self.env.invalidate_all()
            self._set({"requested_start": _round_up(start), "requested_machine_id": machine.id})
            self._notify_proposed(self.requested_start, machine)

    def action_approve_move(self):
        """The head moves the booking to the slot its tester asked for."""
        for booking in self:
            if not booking.has_move_request:
                raise UserError(self.env._("%s has no move waiting.", booking.display_name))
            if not booking.can_book:
                raise AccessError(self.env._("Only the head of the department approves a move."))
            start, machine = booking.requested_start, booking.requested_machine_id
            booking._book(start, machine)
            booking._notify_move_decided(approved=True)
        return True

    def action_refuse_move(self):
        """The head refuses the move, or the tester takes it back; the booking stays where it is."""
        for booking in self:
            if not booking.has_move_request:
                raise UserError(self.env._("%s has no move waiting.", booking.display_name))
            if not booking.can_book and not booking.can_propose:
                raise AccessError(self.env._("Only the tester or the head of the department decides this move."))
            booking._set({"requested_start": False, "requested_machine_id": False})
            if booking.can_book:
                booking._notify_move_decided(approved=False)
        return True

    def _notify_move_decided(self, approved):
        """Tell the tester the head approved or refused the move they asked for."""
        self.ensure_one()
        booking = self.sudo()
        tester = booking.person_id.user_id
        if not tester or tester == self.env.user:
            return
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_MOVE_DECIDED,
            booking,
            f"machine_booking:{booking.id}:{fields.Datetime.now()}:move_decided",
            lambda env: (
                env._("Moving %s is approved.", booking.display_name)
                if approved
                else env._("Moving %s is refused; it stays where it was.", booking.display_name)
            ),
            subject=booking.display_name,
            partners=tester.partner_id,
        )

    def _requested_label(self):
        """When and where the tester asks to move the booking, in the company's time zone."""
        self.ensure_one()
        start = format_datetime(self.env, self.requested_start, tz=self.env.company.tz or "UTC")
        return f"{start} · {self.requested_machine_id.name}" if self.requested_machine_id else start
