from collections import defaultdict
from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_OPERATIONS_BOARD,
    MODEL_PLAN_REVISION,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES
from odoo.addons.sol_laboratory.models.master_data.machine_availability import (
    STATE_CALIBRATION,
    STATE_MAINTENANCE,
    STATE_REPAIR,
    STATE_RETIRED,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_operations_board as OperationsBoardOverviewBase
else:
    OperationsBoardOverviewBase = object

SCOPE_LAB = "lab"
SCOPE_DEPARTMENT = "department"
OPEN_TEST_STATUSES = ("waiting", "assigned", "testing")
DONE_TEST_STATUSES = ("result_entered", "approved")
OPEN_BOOKING_STATUSES = ("proposed", "scheduled", "in_progress")
ACTIVE_REQUEST_STATUSES = ("confirmed", "sample_received", "testing", "awaiting_approval")
COMPLETED_REQUEST_STATUSES = ("completed", "reported")
# The live states of a machine that cannot take a booking now, as the board's machine cards show them.
DOWN_STATES = (STATE_MAINTENANCE, STATE_CALIBRATION, STATE_REPAIR, STATE_RETIRED)
ORDER_LIMIT = 80
COMPLETED_WINDOW_DAYS = 7


def _stamp(value):
    return fields.Datetime.to_string(value) if value else False


def _order_scheduling_status(total, completed, in_progress, scheduled):
    if total and completed == total:
        return "completed"
    if in_progress:
        return "in_progress"
    if total and (scheduled + completed) == total:
        return "scheduled"
    if scheduled or completed:
        return "partial"
    return "unscheduled"


def _order_deadline_status(is_completed, overdue, at_risk):
    if is_completed:
        return "completed"
    if overdue:
        return "overdue"
    if at_risk:
        return "at_risk"
    return "on_track"


# Bảng Điều Hành: order-level workload, scheduling proposals, move requests, and department load for heads.
class OperationsBoardOverview(models.AbstractModel, OperationsBoardOverviewBase):
    _inherit = MODEL_OPERATIONS_BOARD

    def _order_rows(self, scope, now, today):
        """Active test requests and recently completed ones aggregated at the order level, with their tests."""
        requests = self.env[MODEL_TEST_REQUEST].sudo()
        recent_cutoff = now - timedelta(days=COMPLETED_WINDOW_DAYS)
        domain = Domain("status", "in", ACTIVE_REQUEST_STATUSES) | (
            Domain("status", "in", COMPLETED_REQUEST_STATUSES) & Domain("write_date", ">=", recent_cutoff)
        )
        records = requests.search(domain, order="priority desc, committed_date asc, id desc", limit=ORDER_LIMIT)
        dept_filter = self._board_department() if scope == SCOPE_DEPARTMENT else None
        tasks = self.env[MODEL_TASK].sudo()
        # The tests a head can assign now, as the planning board counts them: their testing task is open and nobody's.
        unassigned = set(
            tasks.search(
                tasks._testing_domain()
                & Domain("document_id", "in", records.test_ids.ids)
                & Domain("status", "not in", FINAL_STATUSES)
                & Domain("assignee_id", "=", False)
            ).mapped("document_id")
        )
        rows = []
        for request in records:
            tests = request.test_ids
            if not tests:
                continue
            row = self._build_order_row(request, tests, dept_filter, now, today, unassigned)
            if row:
                rows.append(row)
        rows.sort(
            key=lambda item: (
                item["deadline_status"] == "completed",
                not item["overdue"],
                not item["at_risk"],
                not item["priority"],
                item["committed_date"] or "9999-12-31",
                item["earliest_due"] or "9999-12-31",
                item["code"],
            )
        )
        return rows

    def _build_order_row(self, request, tests, dept_filter, now, today, unassigned_ids):
        test_rows = []
        departments = set()
        completed = 0
        in_progress = 0
        scheduled = 0
        unassigned = 0
        overdue_test = False
        at_risk = False
        earliest_due = None

        for test in tests:
            dept_name = test._testing_department().name or ""
            if dept_filter and dept_name != dept_filter.name:
                continue
            if dept_name:
                departments.add(dept_name)
            booking = test.booking_ids.filtered(lambda item: item.status in OPEN_BOOKING_STATUSES).sorted(
                lambda item: OPEN_BOOKING_STATUSES.index(item.status), reverse=True
            )[:1]
            latest = test.result_ids.sorted("id")[-1:]
            mine = self.env[MODEL_SAMPLE_TEST].browse(test.ids)
            is_done = test.status in DONE_TEST_STATUSES
            is_running = test.status == "testing" or booking.status == "in_progress"
            is_scheduled = booking.status in ("scheduled", "in_progress")
            if is_done:
                completed += 1
            elif is_running:
                in_progress += 1
                scheduled += 1
            elif is_scheduled:
                scheduled += 1
            if test.id in unassigned_ids:
                unassigned += 1
            if not is_done:
                if test.due_date and test.due_date < now:
                    overdue_test = True
                if test.at_risk:
                    at_risk = True
                if test.due_date and (earliest_due is None or test.due_date < earliest_due):
                    earliest_due = test.due_date
            test_rows.append(
                {
                    "id": test.id,
                    "code": test.sample_id.code,
                    "parameter": test.parameter_id.name,
                    "status": test.status,
                    "unassigned": test.id in unassigned_ids,
                    "priority": test.priority or "normal",
                    "at_risk": test.at_risk,
                    "urgent_reason": test.urgent_reason or "",
                    "due": _stamp(test.due_date),
                    "department": dept_name,
                    "person": booking.person_id.name or test.tester_id.name or "",
                    "machine": booking.machine_id.name or "",
                    "machine_id": booking.machine_id.id or False,
                    "method": booking.method_id.name or "",
                    "booking_id": booking.id or False,
                    "booking_status": booking.status or False,
                    "booking_start": _stamp(booking.starts_at),
                    "booking_end": _stamp(booking.ends_at),
                    "result_status": latest.status or False,
                    "rejection_reason": latest._approval_rejection_reason() if latest.status == "rejected" else "",
                    "can_enter_result": mine.can_enter_result,
                    "can_book": booking.status == "proposed" and any(booking._booking_rights()[0]),
                }
            )

        if not test_rows:
            return None
        total = len(test_rows)
        is_completed = request.status in COMPLETED_REQUEST_STATUSES or completed == total
        if is_completed:
            overdue = False
            order_at_risk = False
        elif request.committed_date:
            overdue = request.committed_date < today
            order_at_risk = not overdue and (at_risk or overdue_test)
        else:
            overdue = overdue_test
            order_at_risk = not overdue and at_risk
        return {
            "id": request.id,
            "code": request.code,
            "order_number": request.order_number or "",
            "customer": request.customer_id.name or "",
            "status": request.status,
            "priority": bool(request.priority),
            "committed_date": fields.Date.to_string(request.committed_date) if request.committed_date else False,
            "earliest_due": _stamp(earliest_due),
            "departments": sorted(departments),
            "test_count": total,
            "completed_count": completed,
            "in_progress_count": in_progress,
            "scheduled_count": scheduled,
            "unscheduled_count": max(0, total - completed - scheduled),
            "unassigned_count": unassigned,
            "overdue": overdue,
            "at_risk": order_at_risk,
            "deadline_status": _order_deadline_status(is_completed, overdue, order_at_risk),
            "scheduling_status": _order_scheduling_status(total, completed, in_progress, scheduled),
            "tests": test_rows,
        }

    def _proposal_rows(self, scope):
        """Proposed plan revisions waiting for a head's decision."""
        domain = Domain("status", "=", "proposed")
        if scope == SCOPE_DEPARTMENT:
            domain &= Domain("move_ids.department_id", "=", self._board_department().id)
        revisions = self.env[MODEL_PLAN_REVISION].sudo().search(domain, order="id desc", limit=20)
        rows = []
        for revision in revisions:
            moves = revision.move_ids
            departments = sorted({move.department_id.name for move in moves if move.department_id.name})
            machines = sorted(
                {
                    name
                    for move in moves
                    for name in (move.machine_id.name, move.previous_machine_id.name)
                    if name
                }
            )
            orders = sorted(
                {
                    move.booking_id.sample_test_id.sample_id.request_id.code
                    or move.booking_id.sample_test_id.sample_id.code
                    for move in moves
                    if move.booking_id.sample_test_id
                }
            )
            at_risk_count = len(moves.filtered(lambda item: item.status == "held_back"))
            conflict_count = len(moves.filtered(lambda item: item.status == "conflict"))
            if conflict_count:
                impact = "conflict"
            elif at_risk_count:
                impact = "at_risk"
            else:
                impact = "shifted"
            mine = self.env[MODEL_PLAN_REVISION].browse(revision.ids)
            rows.append(
                {
                    "id": revision.id,
                    "model": MODEL_PLAN_REVISION,
                    "kind": revision.kind,
                    "title": revision.department_id.name or "",
                    "reason": revision.reason or "",
                    "requested_by": "",
                    "requested_date": False,
                    "earliest_date": False,
                    "impact": impact,
                    "departments": departments,
                    "affected_machines": machines,
                    "affected_orders": orders,
                    "moved_count": len(moves),
                    "at_risk_count": at_risk_count,
                    "conflict_count": conflict_count,
                    "commitment_count": len(moves),
                    "can_decide": bool(mine.can_decide),
                    "moves": [
                        {
                            "label": f"{move.booking_id.sample_test_id.sample_id.code} · {move.booking_id.sample_test_id.parameter_id.name}",
                            "department": move.department_id.name or "",
                            "before_machine": move.previous_machine_id.name or "",
                            "before_start": _stamp(move.previous_starts_at),
                            "after_machine": move.machine_id.name or "",
                            "after_start": _stamp(move.starts_at),
                            "status": move.status,
                        }
                        for move in moves[:6]
                    ],
                }
            )
        return rows

    def _move_request_rows(self, scope):
        """Scheduled bookings where a tester requested a move waiting for the Lab Head."""
        domain = Domain("status", "=", "scheduled") & Domain("requested_start", "!=", False)
        if scope == SCOPE_DEPARTMENT:
            domain &= Domain("department_id", "=", self._board_department().id)
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo().search(domain, order="starts_at asc", limit=20)
        return [
            {
                "id": booking.id,
                "code": booking.sample_test_id.sample_id.code,
                "order_code": booking.sample_test_id.sample_id.request_id.code or "",
                "parameter": booking.sample_test_id.parameter_id.name,
                "department": booking.department_id.name or "",
                "person": booking.person_id.name or "",
                "machine": booking.machine_id.name or "",
                "requested_machine": booking.requested_machine_id.name or booking.machine_id.name or "",
                "start": _stamp(booking.starts_at),
                "requested_start": _stamp(booking.requested_start),
                "due": _stamp(booking.due_date),
            }
            for booking in bookings
        ]

    def _unrouted_test_rows(self, scope):
        """For the Lab Head, waiting tests whose parameter has no department method."""
        if scope != SCOPE_LAB:
            return []
        tests = (
            self.env[MODEL_SAMPLE_TEST]
            .sudo()
            .search(
                Domain("status", "=", "waiting")
                & (Domain("accepted_method_id", "=", False) | Domain("accepted_method_id.department_id", "=", False))
                & (Domain("parameter_method_id", "=", False) | Domain("parameter_method_id.department_id", "=", False)),
                order="due_date, id",
                limit=30,
            )
        )
        rows = []
        for sample in tests.sample_id:
            departments = sample._department_by_test()
            for test in tests.filtered(lambda item, sample=sample: item.sample_id == sample):
                if not departments[test]:
                    rows.append(
                        {
                            "id": test.id,
                            "code": sample.code,
                            "order_code": sample.request_id.code or "",
                            "parameter": test.parameter_id.name,
                            "due": _stamp(test.due_date),
                        }
                    )
        return rows

    def _department_overview_rows(self, scope, bookings, orders, machine_cards, day_start):
        """Per-department operational workload: active orders, in-progress tests, unassigned work, overdue load,
        today's booked capacity, and how many machines are down by the live state their cards show."""
        day_end = day_start + timedelta(days=1)
        rows = defaultdict(
            lambda: {
                "bookings": 0,
                "minutes": 0,
                "testers": set(),
                "running": 0,
                "pressing": 0,
                "active_orders": set(),
                "tests_in_progress": 0,
                "unassigned_tests": 0,
                "overdue_tests": 0,
                "at_risk_tests": 0,
                "machine_count": 0,
                "unavailable_machines": 0,
            }
        )
        for card in machine_cards:
            if not card["department"]:
                continue
            row = rows[card["department"]]
            row["machine_count"] += 1
            if card["state"] in DOWN_STATES:
                row["unavailable_machines"] += 1
        for booking in bookings:
            if not booking.starts_at or booking.starts_at >= day_end or booking.ends_at <= day_start:
                continue
            dept = booking.department_id.name or ""
            if not dept:
                continue
            row = rows[dept]
            row["bookings"] += 1
            row["minutes"] += int(
                (min(booking.ends_at, day_end) - max(booking.starts_at, day_start)).total_seconds() // 60
            )
            row["testers"].add(booking.person_id.id)
            row["running"] += booking.status == "in_progress"
        now_str = _stamp(fields.Datetime.now())
        for order in orders:
            if order["deadline_status"] == "completed":
                continue
            for test in order["tests"]:
                dept = test["department"]
                if not dept:
                    continue
                row = rows[dept]
                row["active_orders"].add(order["id"])
                if test["status"] in DONE_TEST_STATUSES:
                    continue
                if test["status"] == "testing" or test["booking_status"] == "in_progress":
                    row["tests_in_progress"] += 1
                if test["unassigned"]:
                    row["unassigned_tests"] += 1
                is_overdue = bool(test["due"] and now_str and test["due"] < now_str)
                if is_overdue:
                    row["overdue_tests"] += 1
                if test["at_risk"]:
                    row["at_risk_tests"] += 1
                if is_overdue or test["at_risk"] or test["priority"] == "urgent":
                    row["pressing"] += 1
        if scope == SCOPE_DEPARTMENT:
            own_name = self._board_department().name or ""
            if own_name:
                rows[own_name]
        result = []
        for name, row in sorted(rows.items()):
            if not name:
                continue
            active_orders = len(row["active_orders"])
            if row["overdue_tests"] >= 3 or (row["overdue_tests"] > 0 and row["unassigned_tests"] >= 3):
                pressure = "high"
            elif row["overdue_tests"] > 0 or row["at_risk_tests"] > 0 or row["unassigned_tests"] >= 2:
                pressure = "moderate"
            else:
                pressure = "normal"
            result.append(
                {
                    "name": name,
                    "bookings": row["bookings"],
                    "minutes": row["minutes"],
                    "running": row["running"],
                    "pressing": row["pressing"],
                    "testers": len(row["testers"] - {False}),
                    "active_orders": active_orders,
                    "tests_in_progress": row["tests_in_progress"],
                    "unassigned_tests": row["unassigned_tests"],
                    "overdue_tests": row["overdue_tests"],
                    "at_risk_tests": row["at_risk_tests"],
                    "machine_count": row["machine_count"],
                    "unavailable_machines": row["unavailable_machines"],
                    "pressure": pressure,
                }
            )
        return result
