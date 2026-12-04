from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_OVERTIME,
    MODEL_PERSON,
    MODEL_PLAN_REVISION,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_plan_revision as PlanRevisionBase
else:
    PlanRevisionBase = object

# Time shown before the earliest and after the latest slot of the moves.
DIFF_MARGIN = timedelta(hours=2)
# Longest period the diff shows, from its earliest slot.
DIFF_LONGEST = timedelta(days=14)
CONSEQUENCE_SAFE = "safe"
CONSEQUENCE_RISK = "risk"
CONSEQUENCE_CONFLICT = "conflict"


def _string(moment):
    return fields.Datetime.to_string(moment) if moment else False


# Phương Án Xếp Lại Lịch: the schedule before and after the revision, on the machines it touches.
class PlanRevisionDiff(models.Model, PlanRevisionBase):
    _inherit = MODEL_PLAN_REVISION

    def get_schedule_diff(self):
        """What the revision changes, for its diff: each move from its old slot to its new one with its consequence, the
        other bookings on the machines it touches, and the times the machines or testers cannot be used. Read with the
        user's access to the revision; bookings the user may not read show only that their machine is taken."""
        self.ensure_one()
        self.check_access("read")
        revision = self.sudo()
        moves = revision.move_ids
        starts = [moment for moment in moves.mapped("previous_starts_at") + moves.mapped("starts_at") if moment]
        ends = [moment for moment in moves.mapped("previous_ends_at") + moves.mapped("ends_at") if moment]
        summary = self._diff_summary(moves)
        if not starts:
            return {"summary": summary, "moves": [], "machines": [], "others": [], "bands": []}
        start = min(starts) - DIFF_MARGIN
        end = min(max(ends) + DIFF_MARGIN, start + DIFF_LONGEST)
        machines = moves.machine_id | moves.previous_machine_id
        bookings = self.env[MODEL_MACHINE_BOOKING]
        others = bookings.sudo().search(
            Domain("machine_id", "in", machines.ids)
            & Domain("id", "not in", moves.booking_id.ids)
            & Domain("status", "in", ("proposed", "scheduled", "in_progress"))
            & Domain("starts_at", "<", end)
            & Domain("ends_at", ">", start)
        )
        readable = set(bookings.search(Domain("id", "in", others.ids)).ids) if others else set()
        return {
            "summary": summary,
            "start": _string(start),
            "end": _string(end),
            "machines": [{"id": machine.id, "name": machine.display_name} for machine in machines.sorted("name")],
            "moves": [self._diff_move(move) for move in moves.sorted("starts_at")],
            "others": [self._diff_other(booking, booking.id in readable) for booking in others],
            "bands": self._diff_bands(machines, moves.booking_id.person_id, start, end),
        }

    def _diff_summary(self, moves):
        consequences = [self._consequence(move) for move in moves]
        shifts = [
            (move.starts_at - move.previous_starts_at).total_seconds() / 60
            for move in moves
            if move.previous_starts_at and move.starts_at and move.status not in ("held_back", "conflict")
        ]
        kinds = dict(self._fields["kind"]._description_selection(self.env))
        return {
            "kind": self.kind,
            "kind_label": kinds.get(self.kind or "", ""),
            "status": self.status,
            "urgent": len(moves.booking_id.filtered(lambda booking: booking.priority == "urgent")),
            "shifted": sum(move.status in ("proposed", "approved", "applied") for move in moves),
            "held_back": sum(move.status == "held_back" for move in moves),
            "conflicts": consequences.count(CONSEQUENCE_CONFLICT),
            "at_risk": consequences.count(CONSEQUENCE_RISK),
            "runs_saved": self.runs_saved,
            "longest_shift": int(max(shifts, default=0)),
        }

    def _consequence(self, move):
        """Safe when the move keeps the test within its internal due date, a risk when it is held back or would finish
        past it, and a conflict when it would move a pinned booking."""
        if move.status == "conflict":
            return CONSEQUENCE_CONFLICT
        due = move.booking_id.sample_test_id.due_date
        if move.status == "held_back" or (due and move.ends_at and move.ends_at > due):
            return CONSEQUENCE_RISK
        return CONSEQUENCE_SAFE

    def _diff_move(self, move):
        booking = move.booking_id
        test = booking.sample_test_id
        return {
            "id": move.id,
            "booking_id": booking.id,
            "code": test.sample_id.code or "",
            "parameter": test.parameter_id.name or "",
            "method": booking.method_id.name or "",
            "person": booking.person_id.name or "",
            "priority": booking.priority or "normal",
            "pinned": booking.is_pinned,
            "status": move.status,
            "consequence": self._consequence(move),
            "machine_id": move.machine_id.id or False,
            "previous_machine_id": move.previous_machine_id.id or False,
            "old_start": _string(move.previous_starts_at),
            "old_end": _string(move.previous_ends_at),
            "new_start": _string(move.starts_at),
            "new_end": _string(move.ends_at),
            "due": _string(test.due_date),
        }

    def _diff_other(self, booking, readable):
        row = {
            "id": booking.id,
            "machine_id": booking.machine_id.id,
            "start": _string(booking.starts_at),
            "end": _string(booking.ends_at),
            "status": booking.status,
            "priority": booking.priority or "normal",
            "pinned": booking.is_pinned,
            "readable": readable,
        }
        if readable:
            row.update(
                code=booking.sample_test_id.sample_id.code or "",
                parameter=booking.sample_test_id.parameter_id.name or "",
                person=booking.person_id.name or "",
            )
        return row

    def _diff_bands(self, machines, people, start, end):
        """The times shaded on the diff: planned service downtime and the end of calibration of each machine, the
        laboratory's non-working hours and the testers' OverTime."""
        bands = []
        for machine in machines:
            for service in machine._downtimes(start, end):
                bands.append(
                    {
                        "kind": "maintenance",
                        "machine_id": machine.id,
                        "start": _string(max(service.downtime_start, start)),
                        "end": _string(min(service.downtime_end, end)),
                        "label": service.display_name,
                    }
                )
            usable_until = machine._usable_until()
            if usable_until < end:
                bands.append(
                    {
                        "kind": "calibration",
                        "machine_id": machine.id,
                        "start": _string(max(usable_until, start)),
                        "end": _string(end),
                        "label": self.env._("Calibration expired"),
                    }
                )
        working = self.env[MODEL_MACHINE_BOOKING]._working_time(self.env[MODEL_PERSON].browse(), start, end)
        cursor = start
        for begin, finish in working:
            if begin > cursor:
                bands.append(
                    {"kind": "off_hours", "machine_id": False, "start": _string(cursor), "end": _string(begin)}
                )
            cursor = max(cursor, finish)
        if cursor < end:
            bands.append({"kind": "off_hours", "machine_id": False, "start": _string(cursor), "end": _string(end)})
        overtimes = (
            self.env[MODEL_OVERTIME]
            .sudo()
            .search([("person_id", "in", people.ids), ("starts_at", "<", end), ("ends_at", ">", start)])
        )
        for overtime in overtimes:
            bands.append(
                {
                    "kind": "overtime",
                    "machine_id": False,
                    "start": _string(max(overtime.starts_at, start)),
                    "end": _string(min(overtime.ends_at, end)),
                    "label": self.env._("OverTime: %s", overtime.person_id.name),
                }
            )
        return bands
