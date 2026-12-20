import math
from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, NamedTuple
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PUSH,
    MODEL_MACHINE_METHOD,
    MODEL_PERSON,
    MODEL_PLAN_REVISION,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import SLOT_MINUTES, _round_up, _slot_length
from odoo.addons.sol_laboratory.services.type_values import value_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_push as MachineBookingPushBase
else:
    MachineBookingPushBase = object


class PushPlan(NamedTuple):
    """What pushing back the day gives: each booking's new interval, what stands in the way, and the urgent slot."""

    moves: list
    problems: list
    length: timedelta | None


# Lùi Lịch Trong Ngày: a head fits an urgent test in by pushing back the rest of a machine's day.
class MachineBookingPush(models.TransientModel, MachineBookingPushBase):
    _name = MODEL_MACHINE_BOOKING_PUSH
    _description = "Push Back the Day"

    if not TYPE_CHECKING:
        # The urgent proposed booking to fit in.
        booking_id = fields.Many2one(MODEL_MACHINE_BOOKING, required=True, ondelete="cascade")
        # Machines in use linked to the booking's testing method.
        available_machine_ids = fields.Many2many(MODEL_MACHINE, compute="_compute_available_machine_ids")
        # The machine whose day is pushed back.
        machine_id = fields.Many2one(MODEL_MACHINE, required=True, domain="[('id', 'in', available_machine_ids)]")
        # When the urgent test starts.
        starts_at = fields.Datetime(
            string="Start", required=True, compute="_compute_starts_at", store=True, readonly=False
        )
        # How many minutes the bookings from the start to the end of that day move later.
        shift_minutes = fields.Integer(
            string="Push Back (minutes)", compute="_compute_shift_minutes", store=True, readonly=False
        )
        # The bookings that move, from and to, and what stands in the way.
        preview = fields.Text(compute="_compute_preview")
        # True when every booking fits after the push-back and the urgent test fits at its start.
        feasible = fields.Boolean(compute="_compute_preview")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        booking = self.env[MODEL_MACHINE_BOOKING].sudo().browse(values.get("booking_id"))
        if booking:
            values.setdefault("machine_id", booking.machine_id.id or self._linked_machines(booking)[:1].id)
        return values

    @api.model
    def _urgent_method(self, booking):
        """The testing method of the urgent booking: its own, or before the plan placed it, that of its test's way."""
        booking = booking.sudo()
        return booking.method_id or booking.sample_test_id.way_id.method_id

    def _linked_machines(self, booking):
        """The machines in use that run the urgent booking's method; one under repair or retired takes no booking."""
        links = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "=", self._urgent_method(booking).id)])
        return links.machine_id.filtered(lambda machine: machine.status == "in_use")

    def _urgent_length(self, booking, machine):
        """How long the urgent test takes on the machine; None when the machine is not linked to its method."""
        link = (
            self.env[MODEL_MACHINE_METHOD]
            .sudo()
            .search([("method_id", "=", self._urgent_method(booking).id), ("machine_id", "=", machine.id)], limit=1)
        )
        return _slot_length(link.duration_minutes) if link else None

    @api.depends("booking_id")
    def _compute_available_machine_ids(self):
        for wizard in self:
            wizard.available_machine_ids = self._linked_machines(wizard.booking_id.sudo())

    @api.depends("machine_id")
    def _compute_starts_at(self):
        """By default the start of the machine's next booking before the urgent test's due date: the slot it takes over."""
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        now = fields.Datetime.now()
        for wizard in self:
            due = wizard.booking_id.sudo().sample_test_id.due_date
            domain = (
                Domain("machine_id", "=", wizard.machine_id.id)
                & Domain("status", "=", "scheduled")
                & Domain("starts_at", ">=", now)
            )
            if due:
                domain &= Domain("starts_at", "<", due)
            following = bookings.search(domain, order="starts_at", limit=1) if wizard.machine_id else bookings
            wizard.starts_at = following.starts_at or _round_up(now)

    @api.depends("booking_id", "machine_id", "starts_at")
    def _compute_shift_minutes(self):
        """Just enough to free the urgent slot: the booking that overlaps it moves to its end."""
        for wizard in self:
            wizard.shift_minutes = 0
            booking, machine = wizard.booking_id.sudo(), wizard.machine_id
            if not (booking and machine and wizard.starts_at):
                continue
            length = wizard._urgent_length(booking, machine)
            if not length:
                continue
            until = _round_up(value_as(wizard.starts_at, datetime)) + length
            overlapping = wizard._day_bookings().filtered(lambda item: value_as(item.starts_at, datetime) < until)
            if overlapping:
                first = min(value_as(item.starts_at, datetime) for item in overlapping)
                needed = (until - first).total_seconds() / 60
                wizard.shift_minutes = math.ceil(needed / SLOT_MINUTES) * SLOT_MINUTES

    @api.depends("booking_id", "machine_id", "starts_at", "shift_minutes")
    def _compute_preview(self):
        for wizard in self:
            if not (wizard.booking_id and wizard.machine_id and wizard.starts_at):
                wizard.preview, wizard.feasible = False, False
                continue
            plan = wizard._push_plan()
            lines = [
                f"{booking.display_name}: {self._time(booking.starts_at)} → {self._time(start)}"
                for booking, start, _end in plan.moves
            ]
            wizard.preview = "\n".join(plan.problems + lines) or self.env._("Nothing moves.")
            wizard.feasible = not plan.problems

    def _time(self, moment):
        zone = ZoneInfo(self.env.company.tz or "UTC")
        return moment.replace(tzinfo=ZoneInfo("UTC")).astimezone(zone).strftime("%H:%M")

    def _day_end(self, moment):
        """The end of the company day the moment falls on."""
        zone = ZoneInfo(self.env.company.tz or "UTC")
        day = moment.replace(tzinfo=ZoneInfo("UTC")).astimezone(zone).date() + timedelta(days=1)
        return datetime.combine(day, time.min, tzinfo=zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

    def _day_bookings(self):
        """The machine's scheduled bookings that have not started, from the urgent start to the end of its day."""
        self.ensure_one()
        start = _round_up(self.starts_at)
        return (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("machine_id", "=", self.machine_id.id)
                & Domain("status", "=", "scheduled")
                & Domain("starts_at", ">=", fields.Datetime.now())
                & Domain("ends_at", ">", start)
                & Domain("starts_at", "<", self._day_end(start)),
                order="starts_at, id",
            )
        )

    def _push_plan(self):
        """Move each of the day's bookings later by the push-back, in order, where its tester, rooms and the machine are
        free and it still ends by its due date; then the urgent test must fit at its start."""
        self.ensure_one()
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        urgent, machine = self.booking_id.sudo(), self.machine_id
        length = self._urgent_length(urgent, machine)
        way = urgent._proposed_way() if urgent.method_id else urgent.sample_test_id.way_id
        if not length:
            return PushPlan(
                [], [self.env._("%s is not linked to the urgent test's method.", machine.display_name)], None
            )
        start = _round_up(self.starts_at)
        shift = timedelta(minutes=self.shift_minutes or 0)
        pushed = self._day_bookings()
        moves, problems, planned = [], [], bookings.browse()
        for booking in pushed:
            new_start = value_as(booking.starts_at, datetime) + shift
            new_end = value_as(booking.ends_at, datetime) + shift
            booking_way = booking._proposed_way()
            due = booking.sample_test_id.due_date
            if booking.is_pinned:
                problems.append(self.env._("%s is pinned where it is.", booking.display_name))
            elif due and new_end > due:
                problems.append(self.env._("%s would end after its due date.", booking.display_name))
            elif not bookings._fits(
                machine,
                new_end - new_start,
                booking.person_id,
                new_start,
                rooms=bookings._room_steps(booking_way),
                way=booking_way,
                sample=booking.sample_test_id.sample_id,
                ignore=pushed | urgent,
                planned=planned,
            ):
                problems.append(
                    self.env._(
                        "%(booking)s has no room at %(time)s.", booking=booking.display_name, time=self._time(new_start)
                    )
                )
            planned |= bookings.new(booking._simulation_values(machine, booking.method_id, new_start, new_end))
            moves.append((booking, new_start, new_end))
        if not urgent.person_id:
            problems.append(self.env._("Assign %s to a tester first.", urgent.display_name))
        elif not bookings._fits(
            machine,
            length,
            urgent.person_id,
            start,
            rooms=bookings._room_steps(way),
            way=way,
            sample=urgent.sample_test_id.sample_id,
            ignore=pushed | urgent,
            planned=planned,
        ):
            problems.append(
                self.env._(
                    "%(booking)s still has no room at %(time)s.", booking=urgent.display_name, time=self._time(start)
                )
            )
        return PushPlan(moves, problems, length)

    def action_request(self):
        """Ask for the push-back: the head of each department whose bookings move allows it. A head who may move every
        one of them allows it at once."""
        self.ensure_one()
        urgent = self.booking_id
        if urgent.sudo().sample_test_id.priority != "urgent":
            raise UserError(self.env._("Only urgent work pushes back the day."))
        urgent._check_permission("edit")
        plan = self._push_plan()
        if plan.problems:
            raise UserError("\n".join(plan.problems))
        if not urgent.sudo().method_id:
            urgent.sudo()._set({"method_id": self._urgent_method(urgent).id})
        start = _round_up(self.starts_at)
        if not plan.moves:
            urgent._propose(start, self.machine_id)
            urgent.action_approve()
            return {"type": "ir.actions.act_window_close"}
        department = urgent.sudo().department_id
        revisions = self.env[MODEL_PLAN_REVISION].sudo()
        revisions._lock_department(department)
        revisions.search(
            [("department_id", "=", department.id), ("status", "=", "proposed"), ("kind", "in", ("urgent", "combine"))]
        ).status = "cancelled"
        revision = revisions.create(
            {
                "department_id": department.id,
                "kind": "push_back",
                "reason": self.env._(
                    "Fits urgent %(booking)s in at %(time)s on %(machine)s by pushing back the rest of the day by "
                    "%(minutes)s minutes.",
                    booking=urgent.display_name,
                    time=self._time(start),
                    machine=self.machine_id.display_name,
                    minutes=self.shift_minutes,
                ),
                "urgent_booking_id": urgent.id,
                "urgent_machine_id": self.machine_id.id,
                "urgent_starts_at": start,
                "shift_minutes": self.shift_minutes,
                "requested_by_id": self.env[MODEL_PERSON]._current().id,
                "move_ids": [
                    (
                        0,
                        0,
                        {
                            "booking_id": booking.id,
                            "department_id": booking.department_id.id,
                            "machine_id": self.machine_id.id,
                            "previous_machine_id": booking.machine_id.id,
                            "previous_starts_at": booking.starts_at,
                            "previous_ends_at": booking.ends_at,
                            "starts_at": new_start,
                            "ends_at": new_end,
                            "status": "proposed",
                        },
                    )
                    for booking, new_start, new_end in plan.moves
                ],
            }
        )
        mine = self.env[MODEL_PLAN_REVISION].browse(revision.ids)
        if mine.move_ids._of_my_departments().filtered(lambda move: move.status == "proposed"):
            mine.action_approve()
        if revision.status == "proposed":
            revision._notify_push_back()
        return {"type": "ir.actions.act_window_close"}
