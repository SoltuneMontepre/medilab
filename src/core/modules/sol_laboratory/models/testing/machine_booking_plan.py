from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES
from odoo.addons.sol_laboratory.models.testing.machine_booking import ACTIVE_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingPlanBase
else:
    MachineBookingPlanBase = object


# What a recalculation of the plans reads again and again and does not change: working time, machines held past their
# end and room closures.
PLAN_CACHE_CONTEXT = "_medilab_plan_cache"


class PlanCache:
    def __init__(self):
        self.values = {}


# Lịch Đặt Máy: a department's plan is its proposed bookings, which the head approves.
class MachineBookingPlan(models.Model, MachineBookingPlanBase):
    _inherit = MODEL_MACHINE_BOOKING

    def _audit_scope(self):
        # A proposed slot reserves nothing and changes with every recalculation; approving it starts its trail.
        return super()._audit_scope().filtered(lambda booking: booking.status != "proposed")

    @api.model
    def _plan(self, departments):
        """Recalculate the plans of the departments.

        Every received sample test of a department's open testing tasks that awaits the plan and has no scheduled or
        running booking has one proposed booking, for the task's assignee when there is one. The plan places them one at a time
        in priority order, each in the earliest slot by its due date where its tester, machine and rooms are free around
        the scheduled bookings and the slots placed before it, or a normal or due-soon one in a run it can join by its due
        date when that leaves no test late. A test without such a slot keeps a proposed booking
        without a slot and is suggested for outsourcing, or flagged as its assignee not being free when another
        authorized person of the department has a slot. Scheduled bookings never move here: urgent work that needs
        their slots gets a plan revision.
        """
        # ponytail: a department's whole plan is recalculated on every change; start from the changed test if plans
        # grow long.
        planner = self
        if not isinstance(self.env.context.get(PLAN_CACHE_CONTEXT), PlanCache):
            planner = self.with_context(**{PLAN_CACHE_CONTEXT: PlanCache()})
        planner._plan_departments(departments)

    @api.model
    def _plan_departments(self, departments):
        tests = self.env[MODEL_SAMPLE_TEST].sudo()
        for department in departments.sudo():
            proposals = self._plan_proposals(department)
            # A slot put in by hand stays, and the plan places the others around it.
            placed = proposals.filtered(lambda booking: bool(booking.is_pinned and booking.starts_at))
            for booking in placed:
                test = booking.sample_test_id
                self._flag_no_slot(test, booking.person_id, department, found=True)
                tests |= test
            waiting = proposals - placed
            moved = self.browse()
            keys = waiting.sample_test_id._plan_keys(department)
            authorized = self._authorized_people(department, waiting.filtered(lambda b: not b.person_id).sample_test_id)
            ordered = waiting.sorted(lambda booking: keys[booking.sample_test_id.id])
            slots = self._plan_slots(department, ordered, placed, authorized)
            for booking in ordered:
                test = booking.sample_test_id
                found = slots[booking]
                values = {"machine_id": False, "starts_at": False, "ends_at": False, "held_person_id": False}
                if found:
                    way, machine, person, start, length = found
                    values = {
                        "machine_id": machine.id,
                        "method_id": way.method_id.id,
                        "starts_at": start,
                        "ends_at": start + length,
                        "held_person_id": False if booking.person_id else person.id,
                    }
                    # The tester of the task is told when the plan moves its proposed slot.
                    if booking.person_id and booking.starts_at and booking.starts_at != start:
                        values["previous_start"] = booking.starts_at
                        moved |= booking
                booking._set_changed(values)
                self._flag_no_slot(test, booking.person_id, department, found)
                tests |= test
            # A test the plan no longer places, or places now, keeps no flag that its assignee is not free.
            not_free = waiting.sample_test_id.filtered("tester_not_free")
            tests.search(
                [
                    ("tester_not_free", "=", True),
                    ("booking_ids.department_id", "=", department.id),
                    ("id", "not in", not_free.ids),
                ]
            ).tester_not_free = False
            reserved = self._reserve_planned(ordered)
            moved -= reserved
            tests |= (
                self.sudo()
                .search([("department_id", "=", department.id), ("status", "in", ACTIVE_STATUSES)])
                .sample_test_id
            )
            tests |= tests.search([("at_risk", "=", True), ("booking_ids.department_id", "=", department.id)])
            moved._notify_proposal_moved()
            self._revise(department)
            self._queue_combining(department)
        tests._refresh_risk()

    @api.model
    def _reserve_planned(self, bookings):
        """Reserve the slots the plan found for tests that have their tester: a free slot by the due date needs no head's
        approval. Each is reserved on its own, so one that cannot be leaves the others reserved and stays proposed.
        Returns the bookings reserved."""
        reserved = self.browse()
        for booking in bookings.filtered(lambda item: item.person_id and item.starts_at and not item.is_pinned):
            try:
                with self.env.cr.savepoint():
                    booking.sudo().with_context(planned_reservation=True).action_approve()
            except UserError:
                continue
            reserved |= booking
        return reserved

    @api.model
    def _cached(self, key, compute):
        cache = self.env.context.get(PLAN_CACHE_CONTEXT)
        if not isinstance(cache, PlanCache):
            return compute()
        if key not in cache.values:
            cache.values[key] = compute()
        return cache.values[key]

    @api.model
    def _working_time(self, person, start, end):
        return list(
            self._cached(("working", person.id, start, end), lambda: super(MachineBookingPlan, self)._working_time(person, start, end))
        )

    @api.model
    def _machine_held_until(self, machine, now, ignore, preload):
        key = ("held", machine.id, now, tuple(ignore.ids) if ignore else (), preload is not None)
        return self._cached(key, lambda: super(MachineBookingPlan, self)._machine_held_until(machine, now, ignore, preload))

    @api.model
    def _room_closures(self, rooms):
        key = ("closures", frozenset(step.location_id.id for step, _offset, _length in rooms), fields.Datetime.now())
        return self._cached(key, lambda: super(MachineBookingPlan, self)._room_closures(rooms))

    @api.model
    def _flag_no_slot(self, test, person, department, found):
        """Suggest outsourcing a test the plan found no slot for by its due date, unless only its assignee, the person,
        is not free: when another authorized person of the department has a slot, flag that instead."""
        not_free = False
        if not found and person:
            others = self._authorized_people(department, test).get(test.parameter_id.id, person.browse()) - person
            not_free = bool(others) and bool(self._recommend_slot(test, list(others), department))
        values = {"outsourcing_suggested": not found and not not_free, "tester_not_free": not_free}
        changed = {name: value for name, value in values.items() if test[name] != value}
        if changed:
            test.write(changed)

    @api.model
    def _plan_slots(self, department, ordered, placed, authorized):
        """The slot of each waiting proposal, in order, as (way, machine, person, start, length) or None: placed so
        that a normal or due-soon test joins a run, unless that leaves a test late that the earliest slots finish by its
        internal due date. Nothing is written."""
        joined = self._place_in_order(department, ordered, placed, authorized, join=True)
        # A test already past its due date is late in every placement, so only the others decide.
        now = fields.Datetime.now()
        if all(
            self._slot_in_time(booking, joined[booking])
            or (booking.sample_test_id.due_date and booking.sample_test_id.due_date <= now)
            for booking in ordered
        ):
            return joined
        earliest = self._place_in_order(department, ordered, placed, authorized, join=False)
        if any(
            self._slot_in_time(booking, earliest[booking]) and not self._slot_in_time(booking, joined[booking])
            for booking in ordered
        ):
            return earliest
        return joined

    @api.model
    def _place_in_order(self, department, ordered, placed, authorized, join):
        """Place the proposals one at a time around the placed ones, each holding its slot for those after it."""
        planned = placed
        slots = {}
        for booking in ordered:
            test = booking.sample_test_id
            # A queued task holds one authorized tester of the department, the one whose slot finishes first.
            people = booking.person_id or authorized.get(test.parameter_id.id, booking.person_id)
            found = (
                self._recommend_slot(
                    test, list(people), department, planned=planned, join=join and test.priority != "urgent"
                )
                if people
                else None
            )
            slots[booking] = found
            if found:
                way, machine, person, start, length = found
                # Unsaved, so that the booking's saved slot, which this calculation replaces, holds nothing.
                planned |= self.sudo().new(
                    {
                        "status": "proposed",
                        "sample_test_id": test.id,
                        "department_id": department.id,
                        "machine_id": machine.id,
                        "method_id": way.method_id.id,
                        "starts_at": start,
                        "ends_at": start + length,
                        "person_id": booking.person_id.id,
                        "held_person_id": False if booking.person_id else person.id,
                    }
                )
        return slots

    @api.model
    def _slot_in_time(self, booking, found):
        """True when the slot finishes by the internal due date of the booking's test, or the test has none."""
        if not found:
            return False
        due = booking.sample_test_id.due_date
        way, machine, _person, start, length = found
        return not due or self._slot_finish((way, machine, start, length)) <= due

    @api.model
    def _authorized_people(self, department, tests):
        """The people of the department authorized for each parameter of the tests, by parameter id, in creation
        order."""
        authorizations = (
            self.env[MODEL_PARAMETER_AUTHORIZATION]
            .sudo()
            .search_fetch([("parameter_id", "in", tests.parameter_id.ids)], ["parameter_id", "person_id"])
        )
        people = {}
        for authorization in authorizations.sorted(lambda authorization: authorization.person_id.id):
            person = authorization.person_id
            if person.department_id == department:
                people[authorization.parameter_id.id] = (
                    people.get(authorization.parameter_id.id, person.browse()) | person
                )
        return people

    @api.model
    def _plan_proposals(self, department):
        """The proposed bookings of the department's plan: one for each sample test it places, for its tester."""
        bookings = self.sudo()
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION]
        tasks = (
            self.env[MODEL_TASK]
            .sudo()
            .search(
                self.env[MODEL_TASK]._testing_domain()
                & Domain("department_id", "=", department.id)
                & Domain("status", "not in", FINAL_STATUSES),
                order="id",
            )
        )
        tests = self.env[MODEL_SAMPLE_TEST].sudo().browse(tasks.mapped("document_id"))
        tests.fetch(["parameter_id", "sample_id", "status"])
        authorized = {
            (authorization.person_id.id, authorization.parameter_id.id)
            for authorization in authorizations.sudo().search_fetch(
                [("person_id", "in", tasks.assignee_id.ids), ("parameter_id", "in", tests.parameter_id.ids)],
                ["person_id", "parameter_id"],
            )
        }
        planned = {}
        for task in tasks:
            test = tests.browse(task.document_id)
            if (
                not test._awaits_plan()
                or test._booking_refusal()
                or test.booking_ids.filtered(lambda booking: booking.status in ACTIVE_STATUSES)
                # Nobody is booked for a parameter they are not authorized for.
                or (
                    task.assignee_id
                    and test.parameter_id
                    and (task.assignee_id.id, test.parameter_id.id) not in authorized
                )
            ):
                continue
            planned[test] = task
        proposals = bookings.search([("status", "=", "proposed"), ("department_id", "=", department.id)], order="id")
        kept = bookings.browse()
        for booking in proposals:
            task = planned.get(booking.sample_test_id)
            if not task or booking.sample_test_id in kept.sample_test_id:
                booking._set({"status": "cancelled"})
                continue
            # A slot chosen for one tester is not kept for another.
            pinned = booking.is_pinned and booking.person_id == task.assignee_id
            booking._set_changed({"task_id": task.id, "person_id": task.assignee_id.id, "is_pinned": pinned})
            kept |= booking
        missing = [test for test in planned if test not in kept.sample_test_id]
        return kept | bookings.create(
            [
                {"sample_test_id": test.id, "task_id": planned[test].id, "person_id": planned[test].assignee_id.id}
                for test in missing
            ]
        )

    def _proposed_way(self):
        """The way of testing of a proposed booking: the test's agreed or chosen way when it uses the booking's method,
        otherwise the department's way of that method for the test's parameter and sample type, as the plan chose it."""
        self.ensure_one()
        test = self.sudo().sample_test_id
        way = test.accepted_method_id or test.parameter_method_id
        if way.method_id == self.method_id:
            return way
        return (
            self.env[MODEL_PARAMETER_METHOD]
            .sudo()
            .search(
                [
                    ("parameter_id", "=", test.parameter_id.id),
                    ("method_id", "=", self.method_id.id),
                    ("department_id", "=", self.sudo().department_id.id),
                    ("applicability_ids.sample_type_id", "=", test.sample_id.sample_type_id.id),
                ],
                limit=1,
            )
        )

    def _set_changed(self, values):
        """Write only the values that change, so recalculating an unchanged plan writes nothing."""
        self.ensure_one()
        changed = {
            name: value
            for name, value in values.items()
            if (self[name].id if self._fields[name].type == "many2one" else self[name]) != value
        }
        if changed:
            self._set(changed)
