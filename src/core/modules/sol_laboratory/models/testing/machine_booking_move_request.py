from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_datetime

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_MOVE_REFUSE,
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_MACHINE_BOOKING_MOVE_DECIDED,
    EVENT_MACHINE_BOOKING_PROPOSED,
)
from odoo.addons.sol_laboratory.constants.tasks import DECIDE_MOVE_ACTION, MOVE_REQUESTED_TRIGGER
from odoo.addons.sol_laboratory.constants.xml_ids import BOOKING_EDITOR_ALL_GROUP
from odoo.addons.sol_laboratory.models.testing.machine_booking import _rooms_end
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingMoveRequestBase
else:
    MachineBookingMoveRequestBase = object

NO_MOVE_REQUEST = {"requested_start": False, "requested_machine_id": False}


# Lịch Đặt Máy: a tester asks the Lab Head to move their reserved booking and keeps its slot until the Lab Head decides.
class MachineBookingMoveRequest(models.Model, MachineBookingMoveRequestBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # Start of the slot the tester asks to move the reserved booking to; empty when nothing is asked.
        requested_start = fields.Datetime(string="Requested Start", readonly=True, copy=False)
        # Machine of that slot.
        requested_machine_id = fields.Many2one(MODEL_MACHINE, string="Requested Machine", readonly=True, copy=False)
        # Why the tester asks to move the booking; kept with the Lab Head's refusal until the next request.
        move_reason = fields.Text(string="Reason to Move", readonly=True, copy=False)
        # Why the Lab Head refused the tester's last move; cleared by the next request.
        move_refusal_reason = fields.Text(string="Move Refused Because", readonly=True, copy=False)
        # True while the move waits for the Lab Head: the booking is still reserved where it was.
        has_move_request = fields.Boolean(compute="_compute_has_move_request")
        # True when the user approves or refuses the waiting move, as the Lab Head.
        can_decide_move = fields.Boolean(compute="_compute_can_decide_move")
        # True when the requested slot, with the steps in its locations, ends after the internal due date.
        move_ends_late = fields.Boolean(compute="_compute_move_ends_late")

    @api.depends("requested_start", "status")
    def _compute_has_move_request(self):
        for booking in self:
            booking.has_move_request = bool(booking.requested_start) and booking.status == "scheduled"

    @api.depends("has_move_request")
    @api.depends_context("uid")
    def _compute_can_decide_move(self):
        decides = self._is_lab_head()
        for booking in self:
            booking.can_decide_move = booking.has_move_request and decides

    @api.depends("has_move_request", "requested_machine_id", "due_date")
    def _compute_move_ends_late(self):
        for booking in self:
            booking.move_ends_late = booking.has_move_request and booking._move_ends_late()

    def write(self, vals):
        leaving = (
            self.browse() if "requested_start" in vals else self.filtered(lambda booking: booking._leaves_slot(vals))
        )
        result = super().write(vals)
        if leaving:
            super(MachineBookingMoveRequest, leaving).write({**NO_MOVE_REQUEST, "move_reason": False})
            self.env[MODEL_TASK]._cancel_for_document(leaving, DECIDE_MOVE_ACTION)
        return result

    def _leaves_slot(self, vals):
        """Whether writing vals takes the booking out of the slot its waiting move request was asked from, which drops
        the request: it goes back to the plan, starts, or takes another start, machine or tester."""
        if not self.requested_start:
            return False
        if vals.get("status", self.status) != "scheduled":
            return True
        changes = {
            "starts_at": lambda value: fields.Datetime.to_datetime(value) != self.starts_at,
            "machine_id": lambda value: (value or False) != self.machine_id.id,
            "person_id": lambda value: (value or False) != self.person_id.id,
        }
        return any(field in vals and changed(vals[field]) for field, changed in changes.items())

    def _move_ends_late(self):
        self.ensure_one()
        booking = self.sudo()
        due = booking.due_date
        if not due or not booking.requested_start:
            return False
        way = booking._proposed_way()
        length = booking._method_length(booking.requested_machine_id, way) if way else None
        if not length and booking.starts_at and booking.ends_at:
            length = booking.ends_at - booking.starts_at
        if not length:
            return False
        return booking.requested_start + max(length, _rooms_end(booking._room_steps(way))) > due

    def _check_move_slot(self, start, machine):
        """Refuse a slot where the booking's tester, the machine or its rooms are not free, or a machine that is not
        linked to its testing method or not fit to use. Returns the rounded start and the slot's length."""
        self.ensure_one()
        start, length = self._check_slot(start, machine)
        refusal = machine and self._machine_refusal(machine.sudo(), start, start + length)
        if refusal:
            raise UserError(refusal)
        return start, length

    def _request_move(self, start, machine, reason):
        """The tester asks the Lab Head to move their reserved booking to a free slot, with a reason. The booking keeps
        its slot, calendar event and rooms until the Lab Head decides; the Lab Head is told."""
        self.ensure_one()
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason to move %s.", self.display_name))
        start, _length = self._check_move_slot(start, machine)
        self._set(
            {
                "requested_start": start,
                "requested_machine_id": machine.id,
                "move_reason": reason,
                "move_refusal_reason": False,
            }
        )
        self._open_move_task()
        self._notify_move_requested()

    def _open_move_task(self):
        """Give the Lab Head a task to decide each booking's waiting move, unless one is open; a new request replaces
        the waiting one in the same task."""
        tasks = self.env[MODEL_TASK]
        for booking in self.sudo().filtered("has_move_request"):
            if not tasks._system_tasks_of(booking, DECIDE_MOVE_ACTION):
                tasks._create_for_event(MOVE_REQUESTED_TRIGGER, document=booking)

    @api.model
    def _open_missing_move_tasks(self):
        """Give the Lab Head the tasks of the moves already waiting without one."""
        self.sudo().search([("requested_start", "!=", False), ("status", "=", "scheduled")])._open_move_task()

    def _check_decides_move(self):
        if not self._is_lab_head():
            raise AccessError(self.env._("Only the Lab Head approves or refuses a move."))
        for booking in self:
            if not booking.has_move_request:
                raise UserError(self.env._("%s has no move waiting.", booking.display_name))

    def action_approve_move(self):
        """The Lab Head moves the booking to the slot its tester asked for, after checking again that its test can be
        booked, its tester is still authorized and the slot is free, even when it ends after the internal due date,
        which puts the test at risk."""
        self._check_decides_move()
        for booking in self:
            test = booking.sudo().sample_test_id
            test._check_bookable()
            self.env[MODEL_PARAMETER_AUTHORIZATION]._check_authorized(booking.sudo().person_id, test.parameter_id)
            start, length = booking._check_move_slot(booking.requested_start, booking.requested_machine_id)
            booking._set(
                {
                    **NO_MOVE_REQUEST,
                    "machine_id": booking.requested_machine_id.id,
                    "starts_at": start,
                    "ends_at": start + length,
                    "is_pinned": True,
                    "move_reason": False,
                    "move_refusal_reason": False,
                    "booked_by_id": self.env[MODEL_PERSON]._current().id,
                    "reserved_at": fields.Datetime.now(),
                }
            )
            booking._plan(booking.sudo().department_id)
            self.env[MODEL_TASK]._close_for_document(booking, DECIDE_MOVE_ACTION)
            booking._notify_move_decided()
        return True

    def action_refuse_move(self):
        """Open the dialog where the Lab Head gives the reason to refuse the move."""
        self.ensure_one()
        self._check_decides_move()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Refuse Move"),
            "res_model": MODEL_MACHINE_BOOKING_MOVE_REFUSE,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_booking_id": self.id},
        }

    def _refuse_move(self, reason):
        """The Lab Head refuses the move with a reason; the booking stays where it is and the tester is told why."""
        self._check_decides_move()
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason to refuse the move."))
        self._set({**NO_MOVE_REQUEST, "move_refusal_reason": reason})
        self.env[MODEL_TASK]._close_for_document(self, DECIDE_MOVE_ACTION)
        for booking in self:
            booking._notify_move_decided(refusal=reason)

    def action_take_back_move(self):
        """The tester takes back their move while it waits; the booking stays where it is."""
        person = self.env[MODEL_PERSON]._current()
        for booking in self:
            if not booking.has_move_request:
                raise UserError(self.env._("%s has no move waiting.", booking.display_name))
            if not person or booking.person_id != person:
                raise AccessError(self.env._("Only the tester of %s takes back its move.", booking.display_name))
        self._set({**NO_MOVE_REQUEST, "move_reason": False})
        self.env[MODEL_TASK]._cancel_for_document(self, DECIDE_MOVE_ACTION)
        return True

    def _notify_move_requested(self):
        """Tell the Lab Head that a tester asks to move their reserved booking, when to and why."""
        self.ensure_one()
        booking = self.sudo()
        deciders = self.env.ref(BOOKING_EDITOR_ALL_GROUP).sudo().all_user_ids.filtered(lambda user: not user.share)
        deciders -= self.env.user
        if not deciders:
            return
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_PROPOSED,
            booking,
            f"machine_booking:{booking.id}:{fields.Datetime.now()}:move_requested",
            lambda env: env._(
                "%(person)s asks to move %(booking)s to %(start)s: %(reason)s",
                person=booking.person_id.name,
                booking=booking.display_name,
                start=notice_datetime(env, booking.requested_start),
                reason=booking.move_reason,
            ),
            subject=booking.display_name,
            partners=deciders.partner_id,
        )

    def _notify_move_decided(self, refusal=None):
        """Tell the tester the Lab Head approved the move they asked for, or refused it and why."""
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
                env._(
                    "Moving %(booking)s is refused; it stays where it was. Reason: %(reason)s",
                    booking=booking.display_name,
                    reason=refusal,
                )
                if refusal
                else env._("Moving %s is approved.", booking.display_name)
            ),
            subject=booking.display_name,
            partners=tester.partner_id,
        )

    def _requested_label(self):
        """When and where the tester asks to move the booking, in the company's time zone."""
        self.ensure_one()
        start = format_datetime(self.env, self.requested_start, tz=self.env.company.tz or "UTC")
        return f"{start} · {self.requested_machine_id.name}" if self.requested_machine_id else start
