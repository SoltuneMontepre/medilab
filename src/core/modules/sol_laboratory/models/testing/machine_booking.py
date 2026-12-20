import math
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal, NamedTuple
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools import SQL, format_datetime

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_CALENDAR_EVENT,
    MODEL_DOCUMENT_LOCK,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.constants.scheduling import (
    CALENDAR_SYNC_CONTEXT,
    CALENDAR_SYNC_TOKEN,
    SCHEDULING_CONTEXT,
    SCHEDULING_TOKEN,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_ids
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingBase
else:
    MachineBookingBase = object

SLOT_MINUTES = 15
ACTIVE_STATUSES = ("scheduled", "in_progress")
# A done booking keeps its interval, so the bookings that shared it still do.
SHARING_STATUSES = (*ACTIVE_STATUSES, "done")
OPEN_STATUSES = ("proposed", *ACTIVE_STATUSES)
# Fields only the scheduler writes, so a reservation never changes its test, tester or pin without the head's approval.
SCHEDULER_FIELDS = frozenset(
    {
        "sample_test_id",
        "method_id",
        "task_id",
        "person_id",
        "held_person_id",
        "previous_start",
        "is_pinned",
        "booked_by_id",
        "reserved_at",
    }
)
# ponytail: a test without a due date is fitted within this many days; give it a due date to plan further ahead.
HORIZON_DAYS = 30
SIMULATION_PRELOAD_CONTEXT = "_medilab_simulation_preload"


# Until when a measurement past its end holds its machine when its tester or head asked for it without an end.
HELD_INDEFINITELY = datetime.max
# The overrun states in which someone asked for the machine past the measurement's end: its tester reported it, or its
# head approved an end or found none. Without them the machine is free again at the end of the booking.
HOLDING_OVERRUN_STATES = ("awaiting_review", "extended", "unknown")


def held_past_end(now):
    """The measurements whose end passed that still hold their machine because their tester or head asked for it. One
    of a cancelled test only keeps its place until its end."""
    return (
        Domain("status", "=", "in_progress")
        & Domain("ends_at", "<=", now)
        & Domain("overrun_state", "in", HOLDING_OVERRUN_STATES)
        & Domain("sample_test_id.status", "!=", "cancelled")
    )


class RoomUse(NamedTuple):
    """A location a proposed booking of the plan being calculated would use, read like a room's calendar event."""

    location_id: Any
    start: datetime
    stop: datetime
    machine_booking_id: Any


class SimulationPreload(NamedTuple):
    """Preloaded read-only scheduling state shared across one simulation run to avoid repeated queries."""

    window: tuple[datetime, datetime]
    usable_until: dict[int, datetime]
    held_machines: dict[int, datetime]
    closures: Any
    working: dict[int, list[tuple[datetime, datetime]]]
    busy: Any
    unsaved_planned: list[tuple[Any, datetime, datetime]]
    capacities: dict[tuple[int, int], int]
    room_events: Any
    planned_room_uses: list[RoomUse]


class SlotConflict(NamedTuple):
    """A resource that blocks a requested move."""

    resource_type: str
    display_name: str | Literal[False]


# How far ahead a refused slot looks for the earliest free time it names.
EARLIEST_FREE_HORIZON = timedelta(days=14)


class SlotAvailability(NamedTuple):
    """The next available start and the resource that blocks the requested start, if any."""

    starts_at: datetime | None
    conflict: SlotConflict | None


def _round_up(moment):
    """The first slot boundary at or after the moment."""
    hour = moment.replace(minute=0, second=0, microsecond=0)
    return hour + timedelta(minutes=math.ceil((moment - hour).total_seconds() / 60 / SLOT_MINUTES) * SLOT_MINUTES)


def _slot_length(minutes):
    """The duration rounded up to whole slots."""
    return timedelta(minutes=math.ceil(minutes / SLOT_MINUTES) * SLOT_MINUTES)


def _rooms_end(rooms):
    """How long after the test's start its last room step ends."""
    return max((offset + length for _step, offset, length in rooms), default=timedelta())


def _room_clash(start, rooms, room_busy):
    """The earliest start from which the location bookings that clash with the rooms of a test starting at start are
    over; None when every room is free."""
    ends = [
        event.stop - offset
        for step, offset, length in rooms
        for event in room_busy
        if event.location_id == step.location_id
        and event.start < start + offset + length
        and event.stop > start + offset
    ]
    return max(ends, default=None)


def _in_working_time(working, start, length, unattended):
    """Whether a run from start keeps to the working time: within one working interval, or starting in one when it is
    unattended."""
    if unattended:
        return any(begin <= start < finish for begin, finish in working)
    return any(begin <= start and start + length <= finish for begin, finish in working)


def _holder(booking):
    """The tester whose time the booking holds: its own, or the one the plan holds for an unassigned task."""
    return booking.person_id or booking.sudo().held_person_id


def _matching_holder(booking, machine, person):
    return bool((machine and booking.machine_id == machine) or (person and _holder(booking) == person))


def _unsaved_planned_spans(planned, machine, person, start_from, limit):
    spans = []
    for booking in planned.filtered(lambda item: not item.id):
        start = booking.starts_at
        end = booking.ends_at
        if (
            isinstance(start, datetime)
            and isinstance(end, datetime)
            and start < limit
            and end > start_from
            and _matching_holder(booking, machine, person)
        ):
            spans.append((booking, start, end))
    return spans


# Lịch Đặt Máy
class MachineBooking(models.Model, MachineBookingBase):
    _name = MODEL_MACHINE_BOOKING
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Machine Booking"
    _order = "starts_at, id"
    # A booking is cancelled, never deleted.
    _permission_actions = ("read", "create", "edit")

    if not TYPE_CHECKING:
        # The machine booked; empty when the way of the sample test needs no machine.
        machine_id = fields.Many2one(MODEL_MACHINE, ondelete="restrict", readonly=True)
        # The sample test booked.
        sample_test_id = fields.Many2one(
            MODEL_SAMPLE_TEST, required=True, ondelete="restrict", readonly=True, index=True
        )
        # The testing method of the sample test's way, stored for the shared-interval constraints.
        method_id = fields.Many2one(MODEL_TESTING_METHOD, ondelete="restrict", readonly=True, string="Testing Method")
        # The testing task the booking belongs to.
        task_id = fields.Many2one(MODEL_TASK, ondelete="restrict", readonly=True, index=True)
        # The department of the testing task, whose plan holds the booking and whose head sees and adjusts it.
        department_id = fields.Many2one(related="task_id.department_id", store=True, index=True)
        # Tester who runs the test; empty on a proposed booking while its testing task is unassigned.
        person_id = fields.Many2one(MODEL_PERSON, ondelete="restrict", readonly=True)
        # Authorized tester of the department whose time the plan holds for a proposed booking while its testing task
        # is unassigned, so that two of them never count on the same tester; nobody is named on the booking.
        held_person_id = fields.Many2one(
            MODEL_PERSON, ondelete="set null", readonly=True, copy=False, groups="base.group_system"
        )
        # The start the proposed slot had before the plan last moved it, while its tester has not approved or seen
        # it moved again; empty otherwise.
        previous_start = fields.Datetime(string="Previous Proposed Start", readonly=True, copy=False)
        # Start of the slot; empty on a proposed booking the plan found no slot for.
        starts_at = fields.Datetime(string="Start")
        # End of the slot: the start plus the duration, rounded up to whole slots.
        ends_at = fields.Datetime(string="End", readonly=True)
        # Proposed, scheduled, in progress, done or cancelled.
        status = fields.Selection(
            [
                ("proposed", "Proposed"),
                ("scheduled", "Scheduled"),
                ("in_progress", "In progress"),
                ("done", "Done"),
                ("cancelled", "Cancelled"),
            ],
            required=True,
            default="proposed",
            readonly=True,
            index=True,
        )
        # True when the head of department placed or moved the booking by hand: plan revisions never move it and report
        # a conflict instead. It lasts while the booking is scheduled or running.
        is_pinned = fields.Boolean(string="Pinned", default=False, readonly=True, copy=False, index=True)
        # The calendar event showing a scheduled booking on the person's schedule; empty while the booking is proposed.
        calendar_event_id = fields.Many2one("calendar.event", ondelete="set null", readonly=True, copy=False)
        # The internal due date of the sample test.
        due_date = fields.Datetime(related="sample_test_id.due_date")
        # The priority class the plan places the sample test in.
        priority = fields.Selection(related="sample_test_id.priority")
        # True when the sample test is at risk of missing its internal due date.
        at_risk = fields.Boolean(related="sample_test_id.at_risk")
        # Steps of the testing method the booking books, which the person follows.
        method_step_ids = fields.One2many(related="method_id.step_ids", string="Method Steps")
        # Hours all the method's steps take, such as ashing before the measurement; the booking holds only the machine.
        method_hours = fields.Float(string="Method Takes (hours)", compute="_compute_method_hours", digits=(16, 1))
        # Calendar events booking the locations of the method's steps for this booking.
        room_event_ids = fields.One2many(MODEL_CALENDAR_EVENT, "machine_booking_id", string="Room Bookings")

    _machine_start_idx = models.Index("(machine_id, starts_at)")
    _person_start_idx = models.Index("(person_id, starts_at)")
    _department_status_idx = models.Index("(department_id, status)")
    _calendar_event_unique = models.Constraint("UNIQUE(calendar_event_id)", "A calendar event shows one booking.")
    _slot_period = models.Constraint("CHECK(ends_at > starts_at)", "A booking ends after it starts.")
    # Bookings overlap on a machine only when they share its interval: the same method, start and end.
    _machine_one_method = models.Constraint(
        "EXCLUDE USING gist (machine_id WITH =, method_id WITH <>, tsrange(starts_at, ends_at) WITH &&) "
        "WHERE (status IN ('scheduled', 'in_progress'))",
        "The machine already runs another testing method at that time.",
    )
    _machine_same_start = models.Constraint(
        "EXCLUDE USING gist (machine_id WITH =, starts_at WITH <>, tsrange(starts_at, ends_at) WITH &&) "
        "WHERE (status IN ('scheduled', 'in_progress'))",
        "The machine already has a booking at that time.",
    )
    _machine_same_end = models.Constraint(
        "EXCLUDE USING gist (machine_id WITH =, ends_at WITH <>, tsrange(starts_at, ends_at) WITH &&) "
        "WHERE (status IN ('scheduled', 'in_progress'))",
        "The machine already has a booking at that time.",
    )

    def _auto_init(self):
        # The overlap constraints compare machines with a GiST index, which needs btree_gist.
        self.env.cr.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
        return super()._auto_init()

    @api.depends("sample_test_id")
    @api.depends_context("lang")
    def _compute_display_name(self):
        for booking in self:
            test = booking.sudo().sample_test_id
            booking.display_name = f"{test.sample_id.code}: {test.parameter_id.name}"

    @api.depends("method_step_ids.duration_minutes")
    def _compute_method_hours(self):
        for booking in self:
            booking.method_hours = sum(booking.sudo().method_step_ids.mapped("duration_minutes")) / 60

    @api.onchange("starts_at")
    def _onchange_starts_at(self):
        for booking in self:
            original = booking._origin
            if booking.status == "scheduled" and booking.starts_at and original.starts_at and original.ends_at:
                length = original.ends_at - original.starts_at
                booking.ends_at = _round_up(booking.starts_at) + length

    @api.constrains("starts_at", "ends_at", "machine_id", "person_id", "status")
    def _check_shared_interval(self):
        now = fields.Datetime.now()
        # A booking joins an interval when it is scheduled, or moves or changes machine while it is.
        placed = self.filtered(lambda booking: booking.status == "scheduled")
        # Two transactions do not see each other's bookings, so each could take the last place of an interval, or the
        # same tester at the same time on two machines. Writing the machine rows, then the testers' rows, makes the
        # later one fail on a concurrent update, which retries its request; the fixed order keeps two from deadlocking.
        for table, ids in (
            (self.env[MODEL_MACHINE]._table, placed.machine_id.ids),
            (self.env[MODEL_PERSON]._table, placed.person_id.ids),
        ):
            if ids:
                self.env.cr.execute(
                    SQL(
                        "UPDATE %s SET write_date = write_date WHERE id IN %s",
                        SQL.identifier(table),
                        tuple(sorted(ids)),
                    )
                )
        for booking in placed:
            sharing = booking._sharing().filtered(lambda other: other.status in ACTIVE_STATUSES)
            if booking.person_id and booking.starts_at and booking.ends_at:
                booking._check_tester_free(sharing)
            if not sharing or not booking.starts_at:
                continue
            if booking.starts_at <= now or "in_progress" in sharing.mapped("status"):
                raise ValidationError(self.env._("%s cannot join an interval that has started.", booking.display_name))
            capacity = self._capacity(booking.machine_id, booking.sample_test_id.parameter_method_id)
            if len((booking | sharing).sample_test_id.sample_id) > capacity:
                raise ValidationError(
                    self.env._(
                        "The interval of %(booking)s is full: it holds %(capacity)s samples.",
                        booking=booking.display_name,
                        capacity=capacity,
                    )
                )

    def _check_tester_free(self, sharing):
        """Refuse a reserved booking whose tester holds another reserved booking at the same time, outside the interval
        it shares."""
        self.ensure_one()
        other = self.sudo().search(
            [
                ("id", "not in", (self | sharing).ids),
                ("person_id", "=", self.person_id.id),
                ("status", "in", ACTIVE_STATUSES),
                ("starts_at", "<", self.ends_at),
                ("ends_at", ">", self.starts_at),
            ],
            limit=1,
        )
        if other:
            raise ValidationError(
                self.env._(
                    "%(tester)s already has %(booking)s at that time.",
                    tester=self.person_id.sudo().name,
                    booking=other.display_name,
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        tests = self.env[MODEL_SAMPLE_TEST].sudo()
        for vals in vals_list:
            if "method_id" not in vals and vals.get("sample_test_id"):
                vals["method_id"] = tests.browse(vals["sample_test_id"]).parameter_method_id.method_id.id
        bookings = super().create(vals_list)
        bookings._sync_schedule()
        return bookings

    def write(self, vals):
        scheduling = self.env.context.get(SCHEDULING_CONTEXT) is SCHEDULING_TOKEN
        if not scheduling and not self.env.su and SCHEDULER_FIELDS & set(vals):
            raise UserError(
                self.env._("The scheduler sets the sample test, testing method, task, tester and pin of a booking.")
            )
        # A person chooses the machine only of a proposed booking, through _propose.
        choosing = "machine_id" in vals and not self.env.su and not scheduling
        if ({"starts_at", "ends_at"} & set(vals) or choosing) and not scheduling:
            # People move a booking only to a slot the scheduler finds free; its length stays the duration.
            vals = dict(vals)
            vals.pop("ends_at", None)
            # A move skips the lock mixin's write, so it checks and releases the edit lock itself.
            locks = self.env[MODEL_DOCUMENT_LOCK] if self.env.su else self._check_lock()
            if "starts_at" in vals or choosing:
                start = fields.Datetime.to_datetime(vals.pop("starts_at")) if "starts_at" in vals else None
                machine = self.env[MODEL_MACHINE].browse(vals.pop("machine_id")) if choosing else None
                if not start and not choosing:
                    raise UserError(self.env._("Cancel the booking instead of clearing its start."))
                for booking in self:
                    if booking.status == "proposed":
                        booking._propose(start or booking.starts_at, booking.machine_id if machine is None else machine)
                    elif choosing:
                        raise UserError(self.env._("Only a proposed booking changes machine."))
                    else:
                        booking._move(start)
            if not vals:
                if locks:
                    locks._own_edits()._release("saved")
                return True
        moving = bool({"status", "starts_at", "person_id", "machine_id"} & set(vals))
        left = self.browse().union(booking._sharing() for booking in self) - self if moving else self.browse()
        result = super().write(vals)
        if moving:
            self._sync_schedule()
            # The bookings left in a shared interval book the rooms again that a leaving booking held for them.
            for booking in left:
                booking._sync_room_events()
        return result

    @api.model
    def _edits_in_views(self):
        # A person places their own proposed bookings without the edit permission; _propose and _move refuse the rest.
        return super()._edits_in_views() or bool(self.env[MODEL_PERSON]._current())

    def _open(self):
        return self.filtered(lambda booking: booking.status in OPEN_STATUSES)

    def _in_use_domain(self):
        # A booking keeps its machine, method and tester in use until it is done or cancelled.
        return Domain("status", "in", OPEN_STATUSES)

    @api.model
    def _is_lab_head(self):
        """Whether the user decides as the Lab Head, who edits the bookings of every department."""
        return self.env.su or "all" in self.env[MODEL_MACHINE_BOOKING]._user_scopes("edit")

    def _set(self, vals):
        if vals.get("status") not in (None, "scheduled", "in_progress"):
            vals = {**vals, "is_pinned": False}
        self.sudo().with_context(**{SCHEDULING_CONTEXT: SCHEDULING_TOKEN}).write(vals)

    def _sharing(self):
        """The other bookings in the interval of an active booking: on its machine, or without one for its person and
        way of testing, with the same method, start and end."""
        self.ensure_one()
        if self.status not in ACTIVE_STATUSES:
            return self.browse()
        return self._interval_mates()

    def _interval_mates(self):
        """The other active or done bookings of the booking's interval, whatever its own status."""
        self.ensure_one()
        domain = (
            Domain("id", "!=", self.id)
            & Domain("status", "in", SHARING_STATUSES)
            & Domain("starts_at", "=", self.starts_at)
            & Domain("ends_at", "=", self.ends_at)
            & Domain("method_id", "=", self.method_id.id)
        )
        if self.machine_id:
            domain &= Domain("machine_id", "=", self.machine_id.id)
        else:
            domain &= (
                Domain("machine_id", "=", False)
                & Domain("person_id", "=", self.person_id.id)
                & Domain("sample_test_id.parameter_method_id", "=", self.sample_test_id.parameter_method_id.id)
            )
        return self.sudo().search(domain)

    @api.model
    def _capacity(self, machine, way):
        """The samples one interval holds for bookings of the way of testing: on the machine, from its link to the way's
        method, or without a machine, from the way."""
        if not machine:
            return way.capacity
        link = (
            self.env[MODEL_MACHINE_METHOD]
            .sudo()
            .search([("machine_id", "=", machine.id), ("method_id", "=", way.method_id.id)], limit=1)
        )
        return link.capacity or 1

    def _check_adjustable(self):
        """The person who runs a booking adjusts it; anyone else needs the permission to edit it."""
        person = self.env[MODEL_PERSON]._current()
        self.filtered(lambda booking: not person or booking.person_id != person)._check_permission("edit")

    def _slot_availability(self, start, length, not_after, rooms, way, sample, machine=None, planned=None, ignore=None):
        """Find a move's next slot on the booking's machine, or the given one, around the planned proposals, and
        identify the first independently unavailable resource. The bookings ignored, the booking itself by default,
        hold nothing."""
        self.ensure_one()
        machine = self.machine_id if machine is None else machine
        ignore = self if ignore is None else ignore
        person = self.person_id
        working = self._working_time(person, start, not_after)
        starts_at = self._free_slot(
            machine,
            length,
            person,
            not_after,
            start,
            ignore,
            working=working,
            planned=planned,
            rooms=rooms,
            way=way,
            sample=sample,
        )
        if starts_at == start:
            return SlotAvailability(starts_at, None)

        if not _in_working_time(working, start, length, self._unattended(person, length)):
            return SlotAvailability(starts_at, SlotConflict("tester", person.display_name))

        without_rooms = self._free_slot(
            machine, length, person, not_after, start, ignore, working=working, way=way, sample=sample, planned=planned
        )
        empty_machine = self.env[MODEL_MACHINE].browse()
        empty_person = self.env[MODEL_PERSON].browse()
        if without_rooms == start:
            for room in rooms:
                room_slot = self._free_slot(
                    empty_machine,
                    length,
                    empty_person,
                    not_after,
                    start,
                    ignore,
                    working=working,
                    planned=planned,
                    rooms=(room,),
                )
                if room_slot != start:
                    return SlotAvailability(starts_at, SlotConflict("room", room[0].location_id.display_name))

        machine_slot = self._free_slot(
            machine,
            length,
            empty_person,
            not_after,
            start,
            ignore,
            working=working,
            planned=planned,
            way=way,
            sample=sample,
        )
        if machine and machine_slot != start:
            return SlotAvailability(starts_at, SlotConflict("machine", machine.display_name))

        person_slot = self._free_slot(
            empty_machine, length, person, not_after, start, ignore, working=working, planned=planned
        )
        if person_slot != start:
            return SlotAvailability(starts_at, SlotConflict("tester", person.display_name))

        return SlotAvailability(starts_at, None)

    def _check_free(self, start, availability, later=None):
        """Refuse a slot that does not start at start, naming the resource that is not free and the earliest free time
        later finds within the days ahead, or that it finds none."""
        if availability.starts_at == start:
            return
        earliest_start = later(start + EARLIEST_FREE_HORIZON).starts_at if later else availability.starts_at
        if not availability.conflict or not availability.conflict.display_name:
            refusal = self.env._("The resources for %(booking)s are not free at that time.", booking=self.display_name)
        else:
            refusal = self.env._(
                "%(resource)s is not free for %(booking)s at that time.",
                resource=availability.conflict.display_name,
                booking=self.display_name,
            )
        if earliest_start and earliest_start > start:
            earliest = self.env._(
                "The earliest free time is %s.", format_datetime(self.env, earliest_start, dt_format="short")
            )
            refusal = f"{refusal} {earliest}"
        elif later and not earliest_start:
            none_found = self.env._("No free time was found in the next %s days.", EARLIEST_FREE_HORIZON.days)
            refusal = f"{refusal} {none_found}"
        raise UserError(refusal)

    def _move(self, start, missed=False):
        self.ensure_one()
        self._check_adjustable()
        if self.status != "scheduled" or not self.starts_at or not self.ends_at:
            raise UserError(self.env._("Only a scheduled booking can be moved."))
        editable = self.env.su or bool(
            self.sudo().search_count(Domain("id", "=", self.id) & self._permission_domain("edit"), limit=1)
        )
        start = _round_up(start)
        # Its tester only asks the Lab Head to move a reserved booking, apart from rescheduling a missed start.
        if not editable and not missed and start != self.starts_at:
            raise UserError(
                self.env._(
                    "Ask the Lab Head to move %s with Book Machine and a reason; it keeps its slot until then.",
                    self.display_name,
                )
            )
        length = self.ends_at - self.starts_at
        way = self.sample_test_id.parameter_method_id
        rooms = self._room_steps(way)
        until = start + max(length, _rooms_end(rooms))
        sample = self.sample_test_id.sample_id
        self._check_free(
            start,
            self._slot_availability(start, length, until, rooms, way, sample),
            lambda horizon: self._slot_availability(start, length, horizon, rooms, way, sample),
        )
        # Whoever may edit the department's bookings, the head, pins the booking where they put it; its own tester moving
        # it leaves a pin as it was.
        by_head = not self.env.su and self.person_id != self.env[MODEL_PERSON]._current() and editable
        self._set({"starts_at": start, "ends_at": start + length, "is_pinned": self.is_pinned or by_head})
        self._plan(self.sudo().department_id)

    def action_cancel(self):
        """Cancel scheduled bookings; their sample tests go back to the plan."""
        self._check_adjustable()
        if any(booking.status != "scheduled" for booking in self):
            raise UserError(self.env._("Only a scheduled booking can be cancelled."))
        self._set({"status": "cancelled"})
        self._plan(self.sudo().department_id)

    def action_start(self):
        self._check_adjustable()
        if any(booking.status != "scheduled" for booking in self):
            raise UserError(self.env._("Only a scheduled booking can be started."))
        self._set({"status": "in_progress"})
        self.sample_test_id._start()

    def action_done(self):
        self._check_adjustable()
        if any(booking.status != "in_progress" for booking in self):
            raise UserError(self.env._("Only a booking in progress can be done."))
        self._set({"status": "done"})
        self._plan(self.sudo().department_id)

    def _sync_schedule(self):
        """Show each active booking on its person's calendar and as the planned time of its testing task.

        The event has no alarm: the reminder job reminds of it, as of planned tasks.
        """
        events = self.env[MODEL_CALENDAR_EVENT].sudo().with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN})
        for booking in self.sudo():
            booking._sync_room_events()
            user = booking.person_id.user_id
            event = booking.calendar_event_id.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN})
            if booking.status not in ACTIVE_STATUSES or not user:
                # A done booking stays on the calendar as the time the test ran.
                if event and booking.status != "done":
                    booking._set({"calendar_event_id": False})
                    event.unlink()
                continue
            values = {
                "name": in_every_language(self.env, booking._event_name),
                "start": booking.starts_at,
                "stop": booking.ends_at,
                "allday": False,
                "user_id": user.id,
                "partner_ids": [Command.set(persisted_ids(user.partner_id))],
                "alarm_ids": [Command.clear()],
                "location": booking.sample_test_id.sample_id.sampling_location_id.display_name or False,
            }
            if event:
                event.write(values)
            else:
                booking._set({"calendar_event_id": events.create(values).id})
        for task in self.sudo().task_id:
            # A proposed slot reserves nothing, so only approved bookings plan the task.
            slots = task.booking_ids.filtered(
                lambda booking: bool(booking.status not in ("proposed", "cancelled") and booking.starts_at)
            )
            planned = {
                "planned_start": min(slots.mapped("starts_at"), default=False),
                "planned_end": max(slots.mapped("ends_at"), default=False),
            }
            # Writing the planned time also drops the task's own event: the bookings' events show it.
            if (task.planned_start, task.planned_end) != (planned["planned_start"], planned["planned_end"]):
                task.write(planned)

    def _event_name(self, lang: str, place=None) -> str:
        """The title of the booking's event in the language: the machine, or the room it books, then the test."""
        self.ensure_one()
        booking = self.sudo().with_context(lang=lang)
        place = (place or booking.machine_id).with_context(lang=lang)
        return f"{place.name}: {booking.display_name}" if place else booking.display_name or ""

    def _sync_room_events(self):
        """Book the locations of the method's steps for the step times of an active booking, on its person's calendar.

        A proposed or cancelled booking frees them; a done one keeps them as the time the steps ran. Bookings sharing an
        interval book each room once, so a booking leaves the steps another one of them holds.
        """
        self.ensure_one()
        events = self.room_event_ids.with_context(**{CALENDAR_SYNC_CONTEXT: CALENDAR_SYNC_TOKEN})
        if self.status not in ACTIVE_STATUSES:
            if self.status != "done":
                events.unlink()
            return
        user = self.person_id.user_id
        attendees = {"user_id": user.id, "partner_ids": [Command.set(persisted_ids(user.partner_id))]}
        held = self._sharing().room_event_ids.step_id
        planned = [
            (step, events.filtered(lambda event, step=step: event.step_id == step)[:1], self.starts_at + offset, length)
            for step, offset, length in self._room_steps(self.sample_test_id.parameter_method_id)
            if step not in held
        ]
        (events - events.browse().union(event for _step, event, _begin, _length in planned)).unlink()
        # The overlap constraint checks each row as it is written: moving later, the last step moves first.
        if any(event and begin > event.start for _step, event, begin, _length in planned):
            planned.reverse()
        for step, event, begin, length in planned:
            values = {"start": begin, "stop": begin + length, "allday": False, **attendees}
            if event:
                event.write(values)
                continue
            events.create(
                {
                    **values,
                    "name": in_every_language(
                        self.env, lambda lang, step=step: self._event_name(lang, step.location_id)
                    ),
                    "location_id": step.location_id.id,
                    "machine_booking_id": self.id,
                    "step_id": step.id,
                }
            )

    @api.model
    def _room_steps(self, way):
        """The steps of the way of testing's method done in a bookable location, as (step, offset from the test's
        start, length): steps run in step number order, each for its duration rounded up to whole slots."""
        rooms, offset = [], timedelta()
        for step in way.sudo().method_id.step_ids.sorted("sequence"):
            length = _slot_length(step.duration_minutes)
            if step.location_id.is_bookable and step.location_id.active:
                rooms.append((step, offset, length))
            offset += length
        return rooms

    @api.model
    def _requeue(self, machines):
        """Return the scheduled bookings that end after their machine stops being fit to use to the plan, without
        recalculating it: _replan_for_methods recalculates the plans that use the machines."""
        late = self.browse()
        for machine in machines:
            late |= self.sudo().search(
                [
                    ("machine_id", "=", machine.id),
                    ("status", "=", "scheduled"),
                    ("ends_at", ">", machine._usable_until()),
                ]
            )
        late._set({"status": "proposed", "starts_at": False, "ends_at": False})

    @api.model
    def _follow_assignment(self, tasks):
        """Hand the bookings of reassigned testing tasks over to the new assignee.

        A running booking keeps running for the new assignee. One not yet running returns to its department's plan for a
        slot in the new assignee's working time, or without a tester when the task goes back to a queue. For a newly
        assigned test whose sample its department has not received, check that it can finish in time, as the plan does.
        """
        for task in tasks.sudo().filtered_domain(self.env[MODEL_TASK]._testing_domain()):
            bookings = task.booking_ids._open()
            waiting = bookings.filtered(lambda booking: booking.status != "in_progress")
            (bookings - waiting)._set({"person_id": task.assignee_id.id})
            waiting._set(
                {
                    "person_id": task.assignee_id.id,
                    "held_person_id": False,
                    "status": "proposed",
                    "starts_at": False,
                    "ends_at": False,
                    "previous_start": False,
                }
            )
            if bookings:
                continue
            test = self.env[MODEL_SAMPLE_TEST].sudo().browse(task.document_id)
            # A test not received by its department is not in the plan yet: tell now whether it can finish in time.
            # A test that awaits no booking, such as one whose result is corrected, keeps its outsourcing suggestion.
            if task.assignee_id and test._awaits_plan() and test._booking_refusal():
                found = self._recommend(test, task.assignee_id, task.department_id)
                self._flag_no_slot(test, task.assignee_id, task.department_id, found)
            elif test.tester_not_free:
                test.tester_not_free = False
        self._plan(tasks.sudo().department_id)

    @api.model
    def _recommend(self, test, person, department, planned=None, due_date=None, ignore=None, method=None):
        """The way of testing, machine, start and slot length that finish the test soonest by its due date for the
        person, as _recommend_slot gives them; None when there is no such slot."""
        found = self._recommend_slot(test, [person], department, planned, due_date, ignore, method)
        if not found:
            return None
        way, machine, _person, start, length = found
        return way, machine, start, length

    @api.model
    def _recommend_slot(
        self, test, people, department, planned=None, due_date=None, ignore=None, method=None, join=False
    ):
        """The way of testing, machine, person, start and slot length that finish the test soonest by its due date,
        among the people, from the department's ways of testing that apply to the sample's type, or only the way the
        customer accepted: on each
        machine linked to the way's method, or without a machine for the way's own duration when the method has none,
        with every bookable room of the way's steps free; None when there is no such slot. planned are the proposed
        bookings the plan being calculated has placed already, which hold their resources as scheduled ones do. The
        due date check asks what-if questions with a due_date other than the test's and with ignore, bookings that
        count as not there; a plan revision also keeps to the testing method of the booking it moves. With join, a run
        the test can join by its due date comes before the slot that finishes first."""
        now = fields.Datetime.now()
        not_after = due_date or test.due_date or now + timedelta(days=HORIZON_DAYS)
        if not_after <= now:
            return None
        working = {person.id: self._working_time(person, _round_up(now), not_after) for person in people}
        return self._choose_slot(
            self._slot_options(test, department, method),
            people,
            not_after,
            sample=test.sudo().sample_id,
            planned=planned,
            ignore=ignore,
            working=working,
            join_by=not_after if join else None,
        )

    @api.model
    def _slot_options(self, test, department, method=None):
        """The ways of testing the test can be placed by, each as (way, machine, minutes, rooms): on each machine linked
        to the way's method, or without a machine for the way's own duration when the method has none."""
        ways = self._slot_ways(test, department, method)
        links = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "in", ways.method_id.ids)])
        # Links come in machine order, so of two machines that finish together the first one wins.
        options = [
            (way, link.machine_id, link.duration_minutes)
            for link in links
            for way in ways
            if way.method_id == link.method_id
        ]
        options += [
            (way, links.machine_id.browse(), way.duration_minutes)
            for way in ways
            if way.duration_minutes and way.method_id not in links.method_id
        ]
        rooms = {way: self._room_steps(way) for way in ways}
        return [(way, machine, minutes, rooms[way]) for way, machine, minutes in options]

    @api.model
    def _slot_ways(self, test, department, method=None):
        """The department's ways of testing the test's parameter that apply to the sample's type, or only the way the
        customer accepted, of the method when one is given and of the earlier measurement's for a retest. Ways that would
        take the test outside the accreditation scope are left out while another keeps it inside."""
        sample = test.sudo().sample_id
        domain = Domain("parameter_id", "=", test.parameter_id.id) & Domain(
            "applicability_ids.sample_type_id", "=", sample.sample_type_id.id
        )
        domain &= Domain("department_id", "=", department.id) if department else Domain("department_id", "!=", False)
        if test.accepted_method_id:
            domain &= Domain("id", "=", test.accepted_method_id.id)
        elif test.parameter_method_id.department_id and (
            not department or test.parameter_method_id.department_id == department
        ):
            domain &= Domain("id", "=", test.parameter_method_id.id)
        if method:
            domain &= Domain("method_id", "=", method.id)
        # A retest runs by the testing method of the earlier measurement.
        measured = test.sudo().result_ids.booking_id.method_id
        if measured:
            domain &= Domain("method_id", "in", measured.ids)
        return test._ways_in_scope(self.env[MODEL_PARAMETER_METHOD].sudo().search(domain))

    @api.model
    def _get_simulation_preload(self) -> SimulationPreload | None:
        preload = self.env.context.get(SIMULATION_PRELOAD_CONTEXT)
        return preload if isinstance(preload, SimulationPreload) else None

    @api.model
    def _slot_limit(self, machine, not_after, preload: SimulationPreload | None):
        if not machine:
            return not_after
        usable = preload.usable_until.get(machine.id) if preload is not None else None
        if usable is None:
            usable = machine._usable_until()
        return min(not_after, usable)

    @api.model
    def _preloaded_spans(self, machine, person, start_from, limit, ignore, preload: SimulationPreload):
        ignore_ids = set(ignore.ids) if ignore else set()
        spans = [
            (booking, booking.starts_at, booking.ends_at)
            for booking in preload.busy
            if (not ignore_ids or booking.id not in ignore_ids)
            and booking.starts_at
            and booking.ends_at
            and booking.starts_at < limit
            and booking.ends_at > start_from
            and _matching_holder(booking, machine, person)
        ]
        spans.extend(
            (booking, start, end)
            for booking, start, end in preload.unsaved_planned
            if start < limit and end > start_from and _matching_holder(booking, machine, person)
        )
        return spans

    @api.model
    def _slot_spans_and_capacity(
        self, machine, person, start_from, limit, way, planned, ignore, preload: SimulationPreload | None
    ):
        if preload is not None:
            spans = self._preloaded_spans(machine, person, start_from, limit, ignore, preload)
            if not way:
                capacity = 0
            elif not machine:
                capacity = way.capacity
            else:
                capacity = preload.capacities.get((machine.id, way.method_id.id), 1)
            return spans, capacity
        holders = Domain.FALSE
        if machine:
            holders |= Domain("machine_id", "=", machine.id)
        if person:
            holders |= Domain("person_id", "=", person.id) | Domain("held_person_id", "=", person.id)
        busy = self.sudo().search_fetch(
            holders
            & (Domain("status", "in", ACTIVE_STATUSES) | Domain("id", "in", [id_ for id_ in planned.ids if id_]))
            & Domain("starts_at", "<", limit)
            & Domain("ends_at", ">", start_from)
            & Domain("id", "not in", ignore.ids if ignore else []),
            [
                "starts_at",
                "ends_at",
                "status",
                "machine_id",
                "method_id",
                "person_id",
                "held_person_id",
                "sample_test_id",
            ],
            order="starts_at",
        )
        spans = [
            (booking, booking.starts_at, booking.ends_at) for booking in busy if booking.starts_at and booking.ends_at
        ]
        # An unsaved planned booking has no id to search by.
        spans.extend(_unsaved_planned_spans(planned, machine, person, start_from, limit))
        return spans, (self._capacity(machine, way) if way else 0)

    @api.model
    def _slot_room_busy(self, rooms, start_from, not_after, planned, ignore, preload: SimulationPreload | None):
        if not rooms:
            return []
        if preload is None:
            return [*self._room_bookings(rooms, start_from, not_after, ignore), *planned._room_uses()]
        loc_ids = {step.location_id.id for step, _offset, _length in rooms}
        ignore_ids = set(ignore.ids) if ignore else set()
        events = [
            event
            for event in preload.room_events
            if event.location_id.id in loc_ids
            and event.start
            and event.stop
            and event.start < not_after
            and event.stop > start_from
            and (not ignore_ids or event.machine_booking_id.id not in ignore_ids)
        ]
        uses = [
            use
            for use in preload.planned_room_uses
            if use.location_id.id in loc_ids and use.start < not_after and use.stop > start_from
        ]
        return [*events, *uses]

    @api.model
    def _slot_working(self, person, start_from, limit, working, preload: SimulationPreload | None):
        if working is not None:
            return working
        if (
            preload is not None
            and person.id in preload.working
            and preload.window[0] <= start_from
            and limit <= preload.window[1]
        ):
            return [
                (max(begin, start_from), min(finish, limit))
                for begin, finish in preload.working[person.id]
                if finish > start_from and begin < limit
            ]
        return self._working_time(person, start_from, limit)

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
        """The earliest start of a free slot of the given length on the machine, or without a machine when it is empty,
        within the person's working time and clear of their other bookings.

        The slot starts on a slot boundary, not before not_before nor now, and ends by not_after while the machine is
        still fit to use. working gives the person's working intervals when the caller has them already. rooms are the
        steps done in a bookable location, from _room_steps: each location must be free for its step's time, which
        ends by not_after. With the way of testing and the sample, the slot may be an interval of the same method, start
        and end that has not started and has a place for the sample. planned are proposed bookings that hold their
        machine, person and rooms like scheduled ones; they may be unsaved records of a simulation. Returns None when
        there is no such slot.
        """
        planned = planned or self.browse()
        preload = self._get_simulation_preload()
        now = fields.Datetime.now()
        start_from = _round_up(max(not_before or now, now))
        limit = self._slot_limit(machine, not_after, preload)
        if start_from + length > limit:
            return None
        spans, capacity = self._slot_spans_and_capacity(
            machine, person, start_from, limit, way, planned, ignore, preload
        )

        def shares(booking, booking_start, booking_end, start):
            # The new booking can join the booking's interval when it starts at start.
            return bool(
                way
                and booking.status != "in_progress"
                and start > now
                and (booking_start, booking_end) == (start, start + length)
                and booking.method_id == way.method_id
                and (
                    booking.machine_id == machine
                    if machine
                    else not booking.machine_id
                    and _holder(booking) == person
                    and booking.sample_test_id.parameter_method_id == way
                )
            )

        rooms_end = _rooms_end(rooms)
        room_busy = self._slot_room_busy(rooms, start_from, not_after, planned, ignore, preload)
        working = self._slot_working(person, start_from, limit, working, preload)
        unattended = self._unattended(person, length)
        bookings_env = self.sudo()
        for work_start, work_end in working:
            start = _round_up(max(work_start, start_from))
            while start + length <= limit and (start < work_end if unattended else start + length <= work_end):
                if start + rooms_end > not_after:
                    return None
                end = start + length
                overlapping = [span for span in spans if span[1] < end and span[2] > start]
                joined = bookings_env.browse([span[0].id for span in overlapping if shares(*span, start)])
                blocking = [span for span in overlapping if span[0] not in joined]
                if joined and len(joined.sample_test_id.sample_id | sample) > capacity:
                    blocking = overlapping
                if blocking:
                    # Try next where a later interval can be joined or where a blocking booking ends.
                    start = _round_up(
                        min(
                            span_start
                            if span_start > start and shares(booking, span_start, span_end, span_start)
                            else span_end
                            for booking, span_start, span_end in blocking
                        )
                    )
                    continue
                # Bookings sharing an interval book its rooms once.
                clash = _room_clash(
                    start, rooms, [event for event in room_busy if event.machine_booking_id not in joined]
                )
                if not clash:
                    return start
                start = _round_up(clash)
        return None

    @api.model
    def _room_bookings(self, rooms, start, end, ignore=None):
        """The bookings of the rooms between start and end, except those of the ignored machine bookings."""
        return (
            self.env[MODEL_CALENDAR_EVENT]
            .sudo()
            .search_fetch(
                Domain("location_id", "in", [step.location_id.id for step, _offset, _length in rooms])
                & Domain("start", "<", end)
                & Domain("stop", ">", start)
                & Domain("machine_booking_id", "not in", ignore.ids if ignore else []),
                ["location_id", "start", "stop", "machine_booking_id"],
            )
        )

    def _room_uses(self):
        """The rooms placed proposed bookings would use, as their scheduled bookings would book them."""
        uses = []
        for booking in self:
            start = booking.starts_at
            if not start:
                continue
            uses += [
                RoomUse(step.location_id, start + offset, start + offset + length, booking)
                for step, offset, length in self._room_steps(booking._proposed_way())
            ]
        return uses

    @api.model
    def _unattended(self, person, length):
        """Whether a run is longer than the person's working day, such as an incubation over days: its tester attends
        only its start, and the machine runs on after the working time."""
        calendar = person.sudo().employee_id.resource_calendar_id or self.env.company.resource_calendar_id
        return bool(calendar.hours_per_day) and length > timedelta(hours=calendar.hours_per_day)

    @api.model
    def _working_time(self, person, start, end):
        """The person's working intervals between start and end, as naive UTC pairs, from their working time."""
        employee = person.sudo().employee_id
        calendar = employee.resource_calendar_id or self.env.company.resource_calendar_id
        resource = employee.resource_id
        # Without a person, the working hours are placed in the laboratory's time zone.
        zone = ZoneInfo(self.env.company.tz or "UTC")
        intervals = calendar._work_intervals_batch(
            start.replace(tzinfo=UTC).astimezone(zone),
            end.replace(tzinfo=UTC).astimezone(zone),
            resource._get_resources_per_tz(),
        )[resource.id]
        return [
            (begin.astimezone(UTC).replace(tzinfo=None), finish.astimezone(UTC).replace(tzinfo=None))
            for begin, finish, _meta in intervals
        ]
