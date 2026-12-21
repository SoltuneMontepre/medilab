from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_TASK_REASSIGN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_book as MachineBookingBookBase
else:
    MachineBookingBookBase = object


# Đặt Lịch Máy: the head books a proposed booking for a tester, machine and start; its tester proposes them instead.
class MachineBookingBook(models.TransientModel, MachineBookingBookBase):
    _name = MODEL_MACHINE_BOOKING_BOOK
    _description = "Book a Machine Slot"

    if not TYPE_CHECKING:
        # The proposed booking to place.
        booking_id = fields.Many2one(MODEL_MACHINE_BOOKING, required=True, ondelete="cascade")
        # True when the user may edit the booking, so booking schedules it at once for the tester they choose.
        can_book = fields.Boolean(compute="_compute_can_book")
        # Person who tests the booking.
        person_id = fields.Many2one(MODEL_PERSON, string="Tester")
        # People of the booking's department authorized to test its parameter.
        authorized_person_ids = fields.Many2many(MODEL_PERSON, compute="_compute_authorized_person_ids")
        # Why the task moves away from the person it is assigned to.
        reason = fields.Text()
        # True when the chosen tester replaces the task's assignee, so a reason is needed.
        reason_required = fields.Boolean(compute="_compute_reason_required")
        # Machines linked to the booking's testing method.
        available_machine_ids = fields.Many2many(MODEL_MACHINE, compute="_compute_available_machine_ids")
        # Machine the booking uses; empty when its testing method needs none.
        machine_id = fields.Many2one(MODEL_MACHINE, domain="[('id', 'in', available_machine_ids)]")
        # When the booking starts.
        starts_at = fields.Datetime(string="Start", required=True)
        # True when the user is the tester of the reserved booking, who only asks the Lab Head to move it.
        asks_move = fields.Boolean(compute="_compute_can_book")
        # Why the tester asks to move their reserved booking.
        move_reason = fields.Text(string="Reason to Move")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        booking = self.env[MODEL_MACHINE_BOOKING].browse(values.get("booking_id"))
        if booking:
            values.setdefault("person_id", booking.person_id.id)
            values.setdefault("machine_id", booking.machine_id.id)
            values.setdefault("starts_at", booking.starts_at)
        return values

    @api.depends("booking_id")
    @api.depends_context("uid")
    def _compute_can_book(self):
        for wizard in self:
            wizard.can_book = bool(wizard.booking_id) and wizard.booking_id._booking_rights()[0][0]
            wizard.asks_move = not wizard.can_book and wizard.booking_id.sudo().status == "scheduled"

    @api.depends("booking_id")
    def _compute_authorized_person_ids(self):
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo()
        # As superuser: the people offered are read by the dialog's domain, not shown.
        for wizard in self.sudo():
            booking = wizard.booking_id
            parameter = booking.sample_test_id.parameter_id
            candidates = authorizations.search([("parameter_id", "=", parameter.id)]).person_id
            wizard.authorized_person_ids = candidates.filtered(
                lambda person, booking=booking, parameter=parameter: (
                    person.department_id == booking.department_id and authorizations._authorized(person, parameter)
                )
            )

    @api.depends("booking_id", "person_id")
    def _compute_reason_required(self):
        for wizard in self:
            assignee = wizard.booking_id.task_id.assignee_id
            wizard.reason_required = bool(assignee and wizard.person_id and assignee != wizard.person_id)

    @api.depends("booking_id")
    def _compute_available_machine_ids(self):
        links = self.env[MODEL_MACHINE_METHOD].sudo()
        for wizard in self:
            method = wizard.sudo().booking_id.method_id
            wizard.available_machine_ids = links.search([("method_id", "=", method.id)]).machine_id

    def action_confirm(self):
        self.ensure_one()
        booking = self.booking_id
        if self.can_book:
            if not self.person_id:
                raise UserError(self.env._("Choose who tests %s.", booking.display_name))
            task = booking.task_id
            if task and task.assignee_id != self.person_id:
                wizard = self.env[MODEL_TASK_REASSIGN].with_context(active_ids=task.ids).create(
                    {"assignee_id": self.person_id.id, "reason": self.reason}
                )
                wizard.line_ids.write({"assignee_id": self.person_id.id})
                wizard.action_confirm()
        booking._book(self.starts_at, self.machine_id, self.move_reason)
        local_start = fields.Datetime.context_timestamp(self, self.starts_at) if self.starts_at else False
        time_text = local_start.strftime("%H:%M %d/%m") if local_start else ""
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": "success",
                "title": self.env._("Machine booked"),
                "message": self.env._(
                    "%(machine)s booked for %(person)s at %(time)s.",
                    machine=self.machine_id.display_name or self.env._("Slot"),
                    person=self.person_id.display_name or "",
                    time=time_text,
                ),
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
