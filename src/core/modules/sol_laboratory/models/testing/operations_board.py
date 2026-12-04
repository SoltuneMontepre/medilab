from collections import defaultdict
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_OPERATIONS_BOARD,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.models.tasks.task import OPEN_STATUSES as OPEN_TASK_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_operations_board as OperationsBoardBase
else:
    OperationsBoardBase = object

SCOPE_LAB = "lab"
SCOPE_DEPARTMENT = "department"
SCOPE_PERSONAL = "personal"

# The live states of a machine, worst first.
STATE_OVERRUN = "overrun"
STATE_BUSY = "busy"
STATE_MAINTENANCE = "maintenance"
STATE_CALIBRATION = "calibration_overdue"
STATE_REPAIR = "under_repair"
STATE_RETIRED = "retired"
STATE_AVAILABLE = "available"
STATE_ORDER = (
    STATE_OVERRUN,
    STATE_BUSY,
    STATE_MAINTENANCE,
    STATE_CALIBRATION,
    STATE_REPAIR,
    STATE_AVAILABLE,
    STATE_RETIRED,
)

OPEN_TEST_STATUSES = ("waiting", "assigned", "testing")
OPEN_BOOKING_STATUSES = ("proposed", "scheduled", "in_progress")
PRIORITY_RANK = {"urgent": 0, "due_soon": 1, "normal": 2}
# How many days ahead the board looks for the machines and methods to prepare.
LOOKAHEAD_DAYS = 7
# How many rows a list on the board shows.
LIST_LIMIT = 40


# Bảng Điều Hành
class OperationsBoard(models.AbstractModel, OperationsBoardBase):
    _name = MODEL_OPERATIONS_BOARD
    _description = "Operations Board"

    @api.model
    def get_board_data(self):
        """The live board of the user: their own work for a tester, their department's for its head and the whole
        laboratory's for the Head of Laboratory. Everything is read once, at the same moment. Someone outside the
        laboratory gets no scope, and the Tasks app opens their tasks instead."""
        scope = self._board_scope()
        if not scope:
            return {"scope": False}
        now = fields.Datetime.now()
        today = self.env[MODEL_SAMPLE]._company_today()
        day_start = self.env[MODEL_SAMPLE]._company_datetime(today, 0)
        horizon = self.env[MODEL_SAMPLE]._company_datetime(today + timedelta(days=LOOKAHEAD_DAYS), 0)
        bookings = self._board_bookings(scope, day_start, horizon)
        machines = self._board_machines(scope, bookings)
        data = {
            "scope": scope,
            "now": fields.Datetime.to_string(now),
            "today": fields.Date.to_string(today),
            "person": self.env[MODEL_PERSON]._current().name or self.env.user.name,
            "department": self._board_department().name or "",
            "bookings": [self._booking_row(booking, now) for booking in bookings],
            "tests": self._test_rows(scope, now),
            "machines": self._machine_cards(scope, machines, bookings, now, horizon),
            "timeline": self._timeline_rows(machines, bookings, day_start, horizon, now),
            "methods": self._method_rows(
                bookings.filtered(lambda booking: booking.starts_at and booking.starts_at >= now)
            ),
        }
        data["work"] = self._work_counts()
        if scope != SCOPE_PERSONAL:
            data["departments"] = self._department_rows(bookings, data["tests"], day_start)
        return data

    def _work_counts(self):
        """The user's open and overdue tasks, those they can claim, and the records waiting for their approval."""
        tasks = self.env[MODEL_TASK]
        mine = tasks.search(Domain("is_mine", "=", True) & Domain("status", "in", OPEN_TASK_STATUSES))
        now = fields.Datetime.now()
        return {
            "tasks": len(mine),
            "overdue": len(mine.filtered(lambda task: task.deadline and task.deadline < now)),
            "claimable": tasks.search_count(Domain("in_my_queue", "=", True)),
            "approvals": tasks._dashboard_approvals(),
        }

    def _board_scope(self):
        if self.env.su:
            return SCOPE_LAB
        scopes = self.env[MODEL_MACHINE_BOOKING]._user_scopes("read")
        if "all" in scopes:
            return SCOPE_LAB
        if "own_department" in scopes and self._board_department():
            return SCOPE_DEPARTMENT
        if self.env[MODEL_PERSON]._current() and self.env[MODEL_TEST_RESULT]._has_permission("create"):
            return SCOPE_PERSONAL
        return None

    def _board_department(self):
        return self.env.user.employee_id.department_id

    def _scope_domain(self, scope, field):
        if scope == SCOPE_LAB:
            return Domain.TRUE
        if scope == SCOPE_DEPARTMENT:
            return Domain(field, "in", self._board_department().ids)
        return Domain.FALSE

    def _board_bookings(self, scope, start, end):
        """The bookings of the scope from the start of today to the horizon, with any still running or held past
        their end; a tester's only their own."""
        model = self.env[MODEL_MACHINE_BOOKING].sudo()
        window = Domain("status", "in", OPEN_BOOKING_STATUSES) & (
            Domain("status", "=", "in_progress") | (Domain("starts_at", "<", end) & Domain("ends_at", ">", start))
        )
        if scope == SCOPE_PERSONAL:
            person = self.env[MODEL_PERSON]._current()
            return model.search(window & Domain("person_id", "=", person.id))
        return model.search(window & self._scope_domain(scope, "department_id"))

    def _booking_row(self, booking, now):
        test = booking.sample_test_id
        overrun = booking.status == "in_progress" and booking.ends_at and booking.ends_at <= now
        return {
            "id": booking.id,
            "own": True,
            "test_id": test.id,
            "code": test.sample_id.code,
            "parameter": test.parameter_id.name,
            "method": booking.method_id.name or "",
            "method_id": booking.method_id.id,
            "machine": booking.machine_id.name or "",
            "machine_id": booking.machine_id.id,
            "location": booking.machine_id.location_id.display_name or "",
            "person": booking.person_id.name or "",
            "department": booking.department_id.name or "",
            "start": fields.Datetime.to_string(booking.starts_at) if booking.starts_at else False,
            "end": fields.Datetime.to_string(booking.ends_at) if booking.ends_at else False,
            "estimated_end": fields.Datetime.to_string(booking.estimated_end) if booking.estimated_end else False,
            "due": fields.Datetime.to_string(booking.due_date) if booking.due_date else False,
            "status": booking.status,
            "priority": booking.priority or "normal",
            "at_risk": booking.at_risk,
            "pinned": booking.is_pinned,
            "missed": booking.is_missed,
            "overrun": bool(overrun),
            "warning": booking.machine_warning or "",
        }

    def _test_rows(self, scope, now):
        """The open tests of the scope, the most pressing first: urgent, then the latest past their due date, then by
        due date."""
        model = self.env[MODEL_SAMPLE_TEST]
        domain = Domain("status", "in", OPEN_TEST_STATUSES)
        if scope == SCOPE_PERSONAL:
            tests = model.search(domain & Domain("is_mine", "in", [True]))
        else:
            tests = model.sudo().search(domain & Domain("due_date", "!=", False))
            if scope == SCOPE_DEPARTMENT:
                department = self._board_department()
                tests = tests.filtered(lambda test: test._testing_department() == department)
            tests = tests.filtered(lambda test: test.at_risk or test.priority != "normal" or test.due_date <= now)
        tests = tests.sudo().sorted(
            lambda test: (PRIORITY_RANK[test.priority or "normal"], not test.at_risk, test.due_date or datetime.max)
        )[:LIST_LIMIT]
        rows = []
        for test in tests:
            booking = test.booking_ids.filtered(lambda item: item.status in OPEN_BOOKING_STATUSES)[:1]
            rows.append(
                {
                    "id": test.id,
                    "code": test.sample_id.code,
                    "parameter": test.parameter_id.name,
                    "due": fields.Datetime.to_string(test.due_date) if test.due_date else False,
                    "priority": test.priority or "normal",
                    "at_risk": test.at_risk,
                    "urgent_reason": test.urgent_reason or "",
                    "status": test.status,
                    "booking_id": booking.id or False,
                    "booking_start": fields.Datetime.to_string(booking.starts_at) if booking.starts_at else False,
                    "booking_end": fields.Datetime.to_string(booking.ends_at) if booking.ends_at else False,
                    "method": booking.method_id.name or "",
                    "person": booking.person_id.name or "",
                    "booking_status": booking.status or False,
                    "machine": booking.machine_id.name or "",
                    "department": test._testing_department().name or "",
                }
            )
        return rows

    def _board_machines(self, scope, bookings):
        """The machines on the board: every machine in use for the laboratory, and for a department or a tester the
        machines their department keeps and those their bookings use."""
        machine_model = self.env[MODEL_MACHINE].sudo()
        if scope == SCOPE_LAB:
            return machine_model.search([("status", "!=", "retired")])
        department = self._board_department()
        kept = (
            machine_model.search([("location_id.department_id", "=", department.id)]) if department else machine_model
        )
        return bookings.machine_id.sudo() | kept

    def _timeline_rows(self, machines, bookings, start, end, now):
        """Every open booking on the board's machines from the start of today to the horizon. The bookings outside the
        user's own scope show only that the machine is taken."""
        others = (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("machine_id", "in", machines.ids)
                & Domain("id", "not in", bookings.ids)
                & Domain("status", "in", OPEN_BOOKING_STATUSES)
                & (
                    Domain("status", "=", "in_progress")
                    | (Domain("starts_at", "<", end) & Domain("ends_at", ">", start))
                )
            )
        )
        rows = [self._booking_row(booking, now) for booking in bookings.filtered("machine_id")]
        rows += [
            {
                "id": booking.id,
                "own": False,
                "machine_id": booking.machine_id.id,
                "method_id": booking.method_id.id,
                "department": booking.department_id.name or "",
                "start": fields.Datetime.to_string(booking.starts_at) if booking.starts_at else False,
                "end": fields.Datetime.to_string(booking.ends_at) if booking.ends_at else False,
                "status": booking.status,
            }
            for booking in others
        ]
        return rows

    def _machine_cards(self, scope, machines, bookings, now, horizon):
        """The machines with their live state, the busiest first."""
        all_bookings = (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("machine_id", "in", machines.ids)
                & Domain("status", "in", ("scheduled", "in_progress"))
                & (Domain("status", "=", "in_progress") | Domain("ends_at", ">", now))
            )
        )
        by_machine = defaultdict(self.env[MODEL_MACHINE_BOOKING].sudo)
        for booking in all_bookings:
            by_machine[booking.machine_id.id] |= booking
        cards = [
            self._machine_card(machine, by_machine[machine.id], bookings, now, scope, horizon) for machine in machines
        ]
        return sorted(
            cards, key=lambda card: (STATE_ORDER.index(card["state"]), card["next_mine"] or "~", card["name"])
        )

    def _machine_card(self, machine, machine_bookings, board_bookings, now, scope, horizon):
        running = machine_bookings.filtered(lambda booking: booking.status == "in_progress")
        downtime = machine._downtimes(now, now + timedelta(seconds=1))[:1]
        state, free_at = STATE_AVAILABLE, now
        if machine.status == "retired" or not machine.active:
            state, free_at = STATE_RETIRED, None
        elif machine.status == "under_repair":
            state, free_at = STATE_REPAIR, None
        elif downtime:
            state, free_at = STATE_MAINTENANCE, downtime.downtime_end
        elif machine._usable_until() <= now:
            state, free_at = STATE_CALIBRATION, None
        elif running:
            past_end = running.filtered(lambda booking: booking.ends_at and booking.ends_at <= now)
            if past_end:
                state = STATE_OVERRUN
                free_at = max(past_end.mapped("estimated_end")) if all(past_end.mapped("estimated_end")) else None
            else:
                state, free_at = STATE_BUSY, max(running.mapped("ends_at"))
        scheduled = machine_bookings.filtered(lambda booking: booking.status == "scheduled" and booking.starts_at)
        next_booking = scheduled.filtered(lambda booking: booking.starts_at >= now).sorted("starts_at")[:1]
        if free_at:
            free_at = self._free_after(free_at, scheduled, machine)
        mine = board_bookings.filtered(
            lambda booking: booking.machine_id == machine and booking.starts_at and booking.starts_at >= now
        ).sorted("starts_at")[:1]
        return {
            "id": machine.id,
            "name": machine.name,
            "code": machine.code,
            "location": machine.location_id.display_name or "",
            "department": machine.location_id.department_id.name or "",
            "state": state,
            "run": self._run_summary(running, private=scope == SCOPE_PERSONAL),
            "free_at": fields.Datetime.to_string(free_at) if free_at else False,
            "until": fields.Datetime.to_string(downtime.downtime_end) if downtime else False,
            "next_booking": fields.Datetime.to_string(next_booking.starts_at) if next_booking else False,
            "next_mine": fields.Datetime.to_string(mine.starts_at) if mine else False,
            "calibration_date": fields.Date.to_string(machine.next_calibration_date)
            if machine.next_calibration_date
            else False,
            "maintenance_date": fields.Date.to_string(machine.next_maintenance_date)
            if machine.next_maintenance_date
            else False,
            "used": machine in board_bookings.machine_id,
            "warnings": sorted({line for line in (mine.machine_warning or "").split("\n") if line}),
            "downtimes": [
                {
                    "name": service.display_name,
                    "start": fields.Datetime.to_string(service.downtime_start),
                    "end": fields.Datetime.to_string(service.downtime_end),
                }
                for service in machine._downtimes(now - timedelta(days=1), horizon)
            ],
        }

    def _free_after(self, moment, scheduled, machine):
        """The first moment from the given one that no scheduled booking or downtime of the machine covers."""
        changed = True
        while changed:
            changed = False
            for booking in scheduled:
                if booking.starts_at <= moment < booking.ends_at:
                    moment, changed = booking.ends_at, True
            for service in machine._downtimes(moment, moment + timedelta(seconds=1)):
                moment, changed = service.downtime_end, True
        return moment

    def _run_summary(self, running, private=False):
        """The measurements running on a machine, those sharing one run counted against its capacity. A tester sees
        the samples and testers of other people's runs only as a count."""
        runs = defaultdict(self.env[MODEL_MACHINE_BOOKING].sudo)
        for booking in running:
            runs[booking.method_id.id, booking.starts_at, booking.ends_at] |= booking
        summary = []
        for (_method, start, end), group in runs.items():
            link = (
                self.env[MODEL_MACHINE_METHOD]
                .sudo()
                .search([("machine_id", "=", group.machine_id.id), ("method_id", "=", group.method_id.id)], limit=1)
            )
            summary.append(
                {
                    "method": group.method_id.name or "",
                    "samples": len(group),
                    "capacity": link.capacity or len(group),
                    "codes": [] if private else group.sample_test_id.sample_id.mapped("code"),
                    "testers": [] if private else sorted(set(group.person_id.mapped("name"))),
                    "start": fields.Datetime.to_string(start) if start else False,
                    "end": fields.Datetime.to_string(end) if end else False,
                }
            )
        return summary

    def _method_rows(self, bookings):
        """The testing methods of the coming bookings, each with its steps once, so the tester prepares them."""
        rows = {}
        for booking in bookings.filtered("method_id").sorted("starts_at"):
            row = rows.setdefault(
                booking.method_id.id,
                {
                    "id": booking.method_id.id,
                    "name": booking.method_id.name,
                    "first_start": fields.Datetime.to_string(booking.starts_at),
                    "machines": [],
                    "samples": 0,
                    "minutes": sum(booking.method_step_ids.mapped("duration_minutes")),
                    "steps": [
                        {
                            "instruction": step.instruction or "",
                            "minutes": step.duration_minutes,
                            "location": step.location_id.display_name or "",
                        }
                        for step in booking.method_step_ids.sorted("sequence")
                    ],
                },
            )
            row["samples"] += 1
            if booking.machine_id.name and booking.machine_id.name not in row["machines"]:
                row["machines"].append(booking.machine_id.name)
        return list(rows.values())

    def _department_rows(self, bookings, tests, day_start):
        """Today's load of each department: its bookings, the hours they hold, the testers busy and its pressing
        tests."""
        day_end = day_start + timedelta(days=1)
        rows = defaultdict(lambda: {"bookings": 0, "minutes": 0, "testers": set(), "running": 0, "pressing": 0})
        for booking in bookings:
            if not booking.starts_at or booking.starts_at >= day_end or booking.ends_at <= day_start:
                continue
            row = rows[booking.department_id.name or ""]
            row["bookings"] += 1
            row["minutes"] += int(
                (min(booking.ends_at, day_end) - max(booking.starts_at, day_start)).total_seconds() // 60
            )
            row["testers"].add(booking.person_id.id)
            row["running"] += booking.status == "in_progress"
        for test in tests:
            rows[test["department"]]["pressing"] += 1
        return [
            {
                "name": name,
                **{key: value for key, value in row.items() if key != "testers"},
                "testers": len(row["testers"] - {False}),
            }
            for name, row in sorted(rows.items())
            if name
        ]
