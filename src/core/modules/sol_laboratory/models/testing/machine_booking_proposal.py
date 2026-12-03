from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_MACHINE_METHOD,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_PROPOSED
from odoo.addons.sol_laboratory.models.testing.machine_booking import _rooms_end, _round_up, _slot_length

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingProposalBase
else:
    MachineBookingProposalBase = object


# Lịch Đặt Máy: the tester puts their proposed booking in a slot and on a machine of their choice for the head to approve.
class MachineBookingProposal(models.Model, MachineBookingProposalBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # True when the user may edit the booking, as the head of its department or the Lab Head.
        can_book = fields.Boolean(compute="_compute_can_book")
        # True when the user is the booking's tester and proposes its slot for the head to approve.
        can_propose = fields.Boolean(compute="_compute_can_book")

    @api.depends_context("uid")
    def _compute_can_book(self):
        for booking, (can_book, can_propose) in zip(self, self._booking_rights(), strict=True):
            booking.can_book, booking.can_propose = can_book, can_propose

    def _booking_rights(self):
        """Whether the user books each booking for a tester, and whether they propose it as its tester, read as
        superuser so that a task's tester learns it of a booking they cannot read yet."""
        editable = self.sudo().filtered_domain(self._permission_domain("edit"))
        person = self.env[MODEL_PERSON]._current()
        rights = []
        for booking in self.sudo():
            can_book = booking in editable
            rights.append((can_book, bool(person) and booking.person_id == person and not can_book))
        return rights

    def action_book(self):
        """Open the dialog that places the proposed booking: the head schedules it, its tester proposes it."""
        self.ensure_one()
        if self.status != "proposed":
            raise UserError(self.env._("Only a proposed booking takes a slot of your choice."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Book Machine") if self.can_book else self.env._("Propose Booking"),
            "res_model": MODEL_MACHINE_BOOKING_BOOK,
            "view_mode": "form",
            "target": "new",
            "context": {"default_booking_id": self.id},
        }

    def _propose(self, start, machine):
        """Put the proposed booking at start on the machine, linked to its testing method, where its tester, the machine
        and its rooms are free around the other pinned proposals. The plan keeps it there, pinned, until it is approved
        or returned to the plan."""
        self.ensure_one()
        self._check_adjustable()
        if self.status != "proposed":
            raise UserError(self.env._("Only a proposed booking takes a slot of your choice."))
        if not start:
            raise UserError(self.env._("Choose when %s starts.", self.display_name))
        # The slot is checked against its tester's time, so a task nobody holds yet is placed by the plan.
        if not self.person_id:
            raise UserError(self.env._("Assign %s to a tester before choosing its slot.", self.display_name))
        start = _round_up(start)
        way = self._proposed_way()
        length = self._method_length(machine, way)
        if length is None:
            if not machine:
                raise UserError(self.env._("Choose a machine for %s.", self.display_name))
            raise UserError(
                self.env._(
                    "%(machine)s is not linked to the testing method of %(booking)s.",
                    machine=machine.display_name,
                    booking=self.display_name,
                )
            )
        if not way:
            raise UserError(self.env._("%s has no way of testing yet, so it cannot be booked.", self.display_name))
        if not length:
            raise UserError(
                self.env._(
                    "The way of testing of %s has no duration, so it cannot be booked. Ask an administrator to give "
                    "it one.",
                    self.display_name,
                )
            )
        rooms = self._room_steps(way)
        department = self.sudo().department_id
        pinned = self.sudo().search(
            [
                ("department_id", "=", department.id),
                ("status", "=", "proposed"),
                ("is_pinned", "=", True),
                ("id", "!=", self.id),
            ]
        )
        until = start + max(length, _rooms_end(rooms))
        sample = self.sudo().sample_test_id.sample_id
        self._check_free(
            start,
            self._slot_availability(start, length, until, rooms, way, sample, machine=machine, planned=pinned),
            lambda horizon: self._slot_availability(
                start, length, horizon, rooms, way, sample, machine=machine, planned=pinned
            ),
        )
        self._set({"machine_id": machine.id, "starts_at": start, "ends_at": start + length, "is_pinned": True})
        self._plan(department)
        if not self.env.su and not self.can_book:
            self._notify_proposed()

    def _notify_proposed(self):
        """Tell the head of the booking's department that its tester proposed a slot for approval."""
        self.ensure_one()
        booking = self.sudo()
        head = booking.department_id.manager_id.user_id
        if not head or head == self.env.user:
            return
        zone = self.env.company.tz or "UTC"
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_PROPOSED,
            booking,
            f"machine_booking:{booking.id}:{booking.starts_at}:{booking.machine_id.id}:proposed",
            self.env._(
                "%(person)s proposes %(booking)s at %(start)s for your approval.",
                person=booking.person_id.name,
                booking=booking.display_name,
                start=format_datetime(self.env, booking.starts_at, tz=zone),
            ),
            subject=booking.display_name,
            partners=head.partner_id,
        )

    def _method_length(self, machine, way):
        """The length of the booking by its testing method: on the machine, from the machine's link to the method; without
        a machine, from the way, when the method has no machine. None when the machine is not linked to the method, or a
        machine is needed and none is given."""
        self.ensure_one()
        links = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "=", self.method_id.id)])
        if machine:
            link = links.filtered(lambda link: link.machine_id == machine)[:1]
            return _slot_length(link.duration_minutes) if link else None
        return None if links else _slot_length(way.duration_minutes)

    def action_return_to_plan(self):
        """Unpin proposed bookings so that the plan places them again."""
        self._check_adjustable()
        if any(booking.status != "proposed" for booking in self):
            raise UserError(self.env._("Only a proposed booking returns to the plan."))
        self._set({"is_pinned": False})
        self._plan(self.sudo().department_id)
