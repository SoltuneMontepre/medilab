from datetime import date, timedelta
from typing import TYPE_CHECKING, Literal

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_OVERTIME,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_PLAN_REVISION,
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES
from odoo.addons.sol_laboratory.services.type_values import value_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardBase

    from odoo.orm.identifiers import IdType
else:
    PlanningBoardBase = object

OPEN_BOOKING_STATUSES = ("proposed", "scheduled", "in_progress")
# How many days ahead the board plans, and back it shows what was booked.
HORIZON_DAYS = 14
HISTORY_DAYS = 60
# How many tests the queue lists.
QUEUE_LIMIT = 200


def _stamp(value):
    return fields.Datetime.to_string(value) if value else False


# Bảng Lập Kế Hoạch: a head of department plans the department's queue on its machines and testers.
class PlanningBoard(models.AbstractModel, PlanningBoardBase):
    _name = MODEL_PLANNING_BOARD
    _description = "Planning Board"

    @api.model
    def get_planning_data(
        self, department_id: "IdType | Literal[False]" = False, start: str | Literal[False] = False, days: int = 1
    ):
        """The department's plan from the start of the given company day for the given days: its queue in the order the
        plan places it, its machines and testers, their bookings and downtime, and what needs the head's attention.
        Without a department, the user's own, or for the Lab Head the first department with testers."""
        departments = self._planning_departments()
        if not departments:
            return {"allowed": False}
        department = self._planning_department(department_id, departments)
        today = self.env[MODEL_SAMPLE]._company_today()
        first = value_as(fields.Date.to_date(start), date) if start else today
        first = min(max(first, today - timedelta(days=HISTORY_DAYS)), today + timedelta(days=HORIZON_DAYS - 1))
        days = max(1, min(int(days or 1), HORIZON_DAYS))
        window_start = self.env[MODEL_SAMPLE]._company_datetime(first, 0)
        window_end = self.env[MODEL_SAMPLE]._company_datetime(first + timedelta(days=days), 0)
        now = fields.Datetime.now()
        tests = self._queue_tests(department)
        bookings = self._window_bookings(department, window_start, window_end)
        machines = self._planning_machines(department, tests, bookings)
        people = self._planning_people(department, tests, bookings)
        capacities = {
            (link.machine_id.id, link.method_id.id): link.capacity
            for link in self.env[MODEL_MACHINE_METHOD].sudo().search([("machine_id", "in", machines.ids)])
        }
        return {
            "allowed": True,
            "now": _stamp(now),
            "today": fields.Date.to_string(today),
            "start": fields.Date.to_string(first),
            "days": days,
            "horizon": HORIZON_DAYS,
            "history": HISTORY_DAYS,
            "department": {"id": department.id, "name": department.name},
            "departments": [{"id": item.id, "name": item.name} for item in departments],
            "queue": self._queue_rows(department, tests, now),
            "queue_limited": len(tests) >= QUEUE_LIMIT,
            "bookings": [self._booking_row(booking, now, capacities) for booking in bookings],
            "others": self._other_rows(department, machines, window_start, window_end, now),
            "machines": self._machine_rows(machines, window_start, window_end),
            "people": self._person_rows(people, window_start, window_end),
            "requests": self._request_rows(department),
            "unrouted": self._unrouted_rows(),
            "can_plan_overtime": self.env[MODEL_OVERTIME]._has_permission("create"),
        }

    def _unrouted_rows(self):
        """For the Lab Head, the open tests whose parameter has no way of testing in any department for the sample's
        type, so no department queues them until the Lab Head routes them."""
        if not self.env.su and "all" not in self.env[MODEL_MACHINE_BOOKING]._user_scopes("edit"):
            return []
        tests = (
            self.env[MODEL_SAMPLE_TEST]
            .sudo()
            .search(
                Domain("status", "=", "waiting")
                & (Domain("accepted_method_id", "=", False) | Domain("accepted_method_id.department_id", "=", False))
                & (Domain("parameter_method_id", "=", False) | Domain("parameter_method_id.department_id", "=", False)),
                order="due_date, id",
            )
        )
        rows = []
        for sample in tests.sample_id:
            departments = sample._department_by_test()
            rows += [
                {
                    "id": test.id,
                    "code": sample.code,
                    "parameter": test.parameter_id.name,
                    "due": _stamp(test.due_date),
                }
                for test in tests.filtered(lambda item, sample=sample: item.sample_id == sample)
                if not departments[test]
            ]
        return rows

    # Scope

    def _request_rows(self, department):
        """The push-backs waiting to move bookings of the department, and whether the user decides them."""
        revisions = (
            self.env[MODEL_PLAN_REVISION]
            .sudo()
            .search(
                [
                    ("kind", "=", "push_back"),
                    ("status", "=", "proposed"),
                    ("move_ids.department_id", "=", department.id),
                ]
            )
        )
        rows = []
        for revision in revisions:
            mine = self.env[MODEL_PLAN_REVISION].browse(revision.ids).move_ids._of_my_departments()
            rows.append(
                {
                    "id": revision.id,
                    "reason": revision.reason,
                    "by": revision.requested_by_id.name or "",
                    "can_approve": bool(mine.filtered(lambda move: move.status == "proposed")),
                    "can_reject": bool(mine),
                }
            )
        return rows

    def _planning_departments(self):
        """The departments the user plans: every department with testers for the Lab Head, their own for a head."""
        scopes = self.env[MODEL_MACHINE_BOOKING]._user_scopes("edit")
        if self.env.su or "all" in scopes:
            people = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo().search([]).person_id
            return people.department_id.sorted("name")
        if "own_department" in scopes:
            return self.env.user.employee_id.department_id
        return self.env[MODEL_DEPARTMENT]

    def _planning_department(self, department_id, departments=None):
        departments = self._planning_departments() if departments is None else departments
        if department_id:
            department = departments.filtered(lambda item: bool(item.id == int(department_id)))
            if not department:
                raise AccessError(self.env._("You do not plan this department."))
            return department
        own = self.env.user.employee_id.department_id
        return own if own in departments else departments[:1]

    # Queue

    def _queue_tests(self, department):
        """The open sample tests of the department's testing tasks, in the order the plan places them; pinned
        proposals first, where the head or tester put them."""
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
        tests = self.env[MODEL_SAMPLE_TEST].sudo().browse(tasks.mapped("document_id")).exists()
        tests = tests.filtered(lambda test: test.status in ("waiting", "assigned", "testing"))
        keys = tests._plan_keys(department)

        def order(test):
            proposal = test.booking_ids.filtered(lambda booking: booking.status == "proposed")[:1]
            return (not (proposal.is_pinned and proposal.starts_at), keys[test.id])

        return tests.sorted(order)[:QUEUE_LIMIT]

    def _queue_rows(self, department, tests, now):
        people = self.env[MODEL_MACHINE_BOOKING]._authorized_people(department, tests)
        links = self.env[MODEL_MACHINE_METHOD].sudo().search([])
        machines_of = {}
        for link in links:
            machines_of.setdefault(link.method_id.id, {})[link.machine_id.id] = link.duration_minutes
        tasks = (
            self.env[MODEL_TASK]
            .sudo()
            .search(
                self.env[MODEL_TASK]._testing_domain()
                & Domain("department_id", "=", department.id)
                & Domain("document_id", "in", tests.ids)
                & Domain("status", "not in", FINAL_STATUSES)
            )
        )
        task_of = {task.document_id: task for task in tasks}
        return [self._queue_row(test, task_of.get(test.id), people, machines_of, now) for test in tests]

    def _queue_row(self, test, task, people, machines_of, now):
        booking = test.booking_ids.filtered(lambda item: item.status in OPEN_BOOKING_STATUSES).sorted(
            lambda item: OPEN_BOOKING_STATUSES.index(item.status), reverse=True
        )[:1]
        refusal = test._booking_refusal() if not booking else ""
        stage = self._queue_stage(test, booking, refusal)
        attention = self._attention(test, booking, now)
        authorized = people.get(test.parameter_id.id, self.env[MODEL_PERSON])
        return {
            "id": test.id,
            "code": test.sample_id.code,
            "parameter": test.parameter_id.name,
            "status": test.status,
            "priority": test.priority or "normal",
            "urgent_reason": test.urgent_reason or "",
            "marked_urgent": test.marked_urgent,
            "due": _stamp(test.due_date),
            "expected_return": fields.Date.to_string(test.sample_id.request_id.committed_date)
            if test.sample_id.request_id.committed_date
            else False,
            "at_risk": test.at_risk,
            "tester_not_free": test.tester_not_free,
            "outsourcing_suggested": test.outsourcing_suggested,
            "task_id": task.id if task else False,
            "tester": task.assignee_id.name if task and task.assignee_id else "",
            "tester_id": task.assignee_id.id if task and task.assignee_id else False,
            "suggested_tester": booking.held_person_id.name or "" if booking.status == "proposed" else "",
            "suggested_tester_id": booking.held_person_id.id or False if booking.status == "proposed" else False,
            "authorized": [{"id": person.id, "name": person.name} for person in authorized],
            "stage": stage,
            "refusal": refusal,
            "booking_id": booking.id or False,
            "booking_status": booking.status or False,
            "pinned": bool(booking.is_pinned),
            "booked_by": booking.booked_by_id.name or "",
            "move_request": booking._requested_label() if booking.has_move_request else "",
            "move_reason": booking.move_reason or "",
            "move_refusal_reason": booking.move_refusal_reason or "",
            "move_ends_late": booking.has_move_request and booking._move_ends_late(),
            "can_decide_move": booking.has_move_request and self.env[MODEL_MACHINE_BOOKING]._is_lab_head(),
            "start": _stamp(booking.starts_at),
            "end": _stamp(booking.ends_at),
            "previous_start": _stamp(booking.previous_start),
            "machine": booking.machine_id.name or "",
            "machine_id": booking.machine_id.id or False,
            "method": booking.method_id.name or "",
            "method_id": booking.method_id.id or False,
            "sample_id": test.sample_id.id,
            "machine_ids": list(machines_of.get(booking.method_id.id, {})),
            # Minutes the test takes on each machine linked to its method, which the board previews while dragging.
            "minutes_by_machine": {str(key): value for key, value in machines_of.get(booking.method_id.id, {}).items()},
            "minutes": int((booking.ends_at - booking.starts_at).total_seconds() // 60)
            if booking.starts_at and booking.ends_at
            else (booking.sample_test_id.parameter_method_id.duration_minutes or 0),
            "attention": attention,
            "ways_out": self._ways_out(test, booking) if attention else [],
        }

    def _queue_stage(self, test, booking, refusal):
        """Where the test stands in the plan, from waiting for its sample to running."""
        if refusal:
            return "waiting_sample"
        if not booking:
            return "unplanned"
        if booking.status == "in_progress":
            return "running"
        if booking.status == "scheduled":
            return (
                "to_approve"
                if booking.has_move_request and self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
                else "scheduled"
            )
        if not booking.starts_at:
            return "no_slot"
        if booking.is_pinned:
            return "to_approve" if booking.person_id else "pinned"
        return "planned"

    def _attention(self, test, booking, now):
        """Why the test needs the head: the first of no slot, its tester not free, past its end, a missed start, past
        its due date or at risk. Empty when it is on track."""
        if booking.status == "in_progress" and booking.ends_at and booking.ends_at <= now:
            return "overrun"
        if booking.status == "proposed" and not booking.starts_at:
            return "tester_not_free" if test.tester_not_free else "no_slot"
        if test.tester_not_free:
            return "tester_not_free"
        if booking and booking.is_missed:
            return "missed"
        if test.due_date and test.due_date < now:
            return "past_due"
        if test.at_risk:
            return "at_risk"
        return ""

    # Timeline

    def _window_domain(self, start, end):
        """Open bookings that overlap the period, and every running one: a measurement past its end holds its machine
        until its result is entered or the head approves when it ends."""
        overlapping = Domain("starts_at", "<", end) & Domain("ends_at", ">", start)
        finished = Domain("status", "=", "done") | (
            Domain("status", "=", "cancelled") & Domain("reserved_at", "!=", False)
        )
        return Domain("status", "=", "in_progress") | (
            (Domain("status", "in", OPEN_BOOKING_STATUSES) | finished) & overlapping
        )

    def _window_bookings(self, department, start, end):
        return (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("department_id", "=", department.id) & self._window_domain(start, end),
                order="starts_at",
            )
        )

    def _booking_row(self, booking, now, capacities):
        test = booking.sample_test_id
        return {
            "id": booking.id,
            "test_id": test.id,
            "sample_id": test.sample_id.id,
            "capacity": capacities.get((booking.machine_id.id, booking.method_id.id), 1),
            "code": test.sample_id.code,
            "parameter": test.parameter_id.name,
            "method": booking.method_id.name or "",
            "method_id": booking.method_id.id,
            "machine": booking.machine_id.name or "",
            "machine_id": booking.machine_id.id or False,
            "person": booking.person_id.name or booking.held_person_id.name or "",
            "person_id": booking.person_id.id or booking.held_person_id.id or False,
            "held": not booking.person_id and bool(booking.held_person_id),
            "start": _stamp(booking.starts_at),
            "end": _stamp(booking.ends_at),
            "due": _stamp(booking.due_date),
            "status": booking.status,
            "priority": booking.priority or "normal",
            "at_risk": booking.at_risk,
            "pinned": booking.is_pinned,
            "missed": booking.is_missed,
            "booked_by": booking.booked_by_id.name or "",
            "overrun": booking.status == "in_progress" and bool(booking.ends_at) and booking.ends_at <= now,
            "holds": bool(booking._holds_until(now)),
            "estimated_end": _stamp(booking.estimated_end),
        }

    def _other_rows(self, department, machines, start, end, now):
        """The bookings of other departments on the board's machines: only that the machine is taken."""
        others = (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("machine_id", "in", machines.ids)
                & Domain("department_id", "!=", department.id)
                & self._window_domain(start, end)
            )
        )
        return [
            {
                "id": booking.id,
                "machine_id": booking.machine_id.id,
                "department": booking.department_id.name or "",
                "status": booking.status,
                "start": _stamp(booking.starts_at),
                "end": _stamp(booking.ends_at),
                "overrun": booking.status == "in_progress" and bool(booking.ends_at) and booking.ends_at <= now,
                "holds": bool(booking._holds_until(now)),
                "estimated_end": _stamp(booking.estimated_end),
            }
            for booking in others
        ]

    def _planning_machines(self, department, tests, bookings):
        """The machines the department keeps, those its tests' methods can use and those its bookings use."""
        machines = self.env[MODEL_MACHINE].sudo()
        kept = machines.search(
            [("location_id.department_id", "=", department.id), ("status", "!=", "retired")], order="name"
        )
        methods = tests.booking_ids.filtered(lambda booking: booking.status in OPEN_BOOKING_STATUSES).method_id
        linked = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "in", methods.ids)]).machine_id
        return (kept | linked.filtered(lambda machine: machine.status != "retired") | bookings.machine_id).sorted(
            "name"
        )

    def _machine_rows(self, machines, start, end):
        return [
            {
                "id": machine.id,
                "name": machine.name,
                "code": machine.code or "",
                "location": machine.location_id.display_name or "",
                "status": machine.status,
                "downtimes": [
                    {
                        "name": service.display_name,
                        "start": _stamp(service.downtime_start),
                        "end": _stamp(service.downtime_end),
                    }
                    for service in machine._downtimes(start, end)
                ],
            }
            for machine in machines
        ]

    def _planning_people(self, department, tests, bookings):
        """The department's people authorized for a parameter, and anyone its tests or bookings hold."""
        authorized = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo().search([]).person_id
        people = authorized.filtered(lambda person: person.department_id == department)
        return (people | bookings.person_id | bookings.held_person_id).sorted("name")

    def _person_rows(self, people, start, end):
        overtimes = (
            self.env[MODEL_OVERTIME]
            .sudo()
            .search(
                Domain("person_id", "in", people.ids) & Domain("starts_at", "<", end) & Domain("ends_at", ">", start)
            )
        )
        return [
            {
                "id": person.id,
                "name": person.name,
                "overtimes": [
                    {"start": _stamp(overtime.starts_at), "end": _stamp(overtime.ends_at), "reason": overtime.reason}
                    for overtime in overtimes.filtered(lambda item, person=person: item.person_id == person)
                ],
            }
            for person in people
        ]
