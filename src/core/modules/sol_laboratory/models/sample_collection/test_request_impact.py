from datetime import date, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.feasibility import (
    IMPACT_INFEASIBLE,
    IMPACT_NONE,
    IMPACT_RISK,
    IMPACT_SAFE,
    REASON_LAB_DATA_INCOMPLETE,
    REASON_NOT_BEFORE_DATE,
    REASON_OVERRUN_UNESTIMATED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE_BOOKING,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import HORIZON_DAYS, _round_up
from odoo.addons.sol_laboratory.models.testing.sample_test_priority import PRIORITY_RANKS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestImpactBase
else:
    TestRequestImpactBase = object

# What a row of an impact says happens to a test: the order's own test is placed, another test moves and still finishes
# by its internal due date, another test moves past it, or a scheduled booking moves.
MOVE_INCOMING = "incoming"
MOVE_SHIFTED = "shifted"
MOVE_AT_RISK = "at_risk"
MOVE_COMMITMENT = "commitment"


# Yêu Cầu Thử Nghiệm: what accepting a priority request would do to the laboratory's work. One simulation places the
# order behind all held work, ahead of the work an urgent order goes before, and ahead of the scheduled bookings that may
# move; comparing each with where the same work goes without the order tells which work moves and whether it still
# finishes in time. It only reads.
class TestRequestImpact(models.Model, TestRequestImpactBase):
    _inherit = MODEL_TEST_REQUEST

    @api.model
    def _priority_runs(self, items, start=None, lift=True):
        """Simulate the order of the items, (sample key, way), from start three ways, once for any number of requested
        dates: behind all the work the laboratory holds, ahead of the work an urgent order goes before, and, when lift,
        ahead of the scheduled bookings that have not started and are not pinned as well. Returns the earliest return
        date of each, False when a way has no slot, and the rows of what each moves."""
        start = start or fields.Datetime.now()
        for _key, way in items:
            if way.sudo().subcontractor_id and not way.sudo().turnaround_days:
                return {"reason": REASON_LAB_DATA_INCOMPLETE}
        behind = self._impact_run(items, start, ahead=False)
        ahead = self._impact_run(items, start, ahead=True)
        baseline = self._impact_run(items, start, ahead=True, with_order=False)
        runs = {
            "reason": False,
            "behind": self._impact_date(behind, start),
            "ahead": self._impact_date(ahead, start),
            "ahead_rows": self._impact_rows(baseline, ahead),
            "lifted": False,
            "lifted_rows": [],
            "incoming": self._incoming_rows(behind),
            # A measurement past its end whose head has not estimated it yet holds the machine without an end.
            "overrun": bool(ahead["missing"]) and self._held_without_estimate([way for _key, way in items]),
        }
        if lift and ahead["lifted_candidates"]:
            lifted = self._impact_run(items, start, ahead=True, lift=True)
            runs["lifted"] = self._impact_date(lifted, start)
            runs["lifted_rows"] = self._impact_rows(baseline, lifted)
            runs["lifted_incoming"] = self._incoming_rows(lifted)
        runs["ahead_incoming"] = self._incoming_rows(ahead)
        return runs

    @api.model
    def _classify_priority(self, runs, requested_date):
        """The impact of accepting the order for the requested date from its runs: no impact when it fits behind the held
        work, safe when going ahead moves only work that still finishes in time, a risk when that leaves work late or
        moves a scheduled booking, infeasible otherwise. Returns the impact, the earliest feasible date, the reason
        group Sales sees and the rows of the moves and the order's own slots. An infeasible date carries the best
        arrangement, which the Head of Laboratory may still approve."""
        if runs.get("reason"):
            return {"impact": IMPACT_INFEASIBLE, "date": False, "reason": runs["reason"], "rows": []}
        if runs["behind"] and requested_date and runs["behind"] <= requested_date:
            return {"impact": IMPACT_NONE, "date": runs["behind"], "reason": False, "rows": runs["incoming"]}
        if runs["ahead"] and requested_date and runs["ahead"] <= requested_date:
            rows = runs["ahead_rows"]
            return {
                "impact": self._impact_of(rows),
                "date": runs["ahead"],
                "reason": False,
                "rows": runs["ahead_incoming"] + rows,
            }
        if runs["lifted"] and requested_date and runs["lifted"] <= requested_date:
            rows = runs["lifted_rows"]
            return {
                "impact": IMPACT_RISK if rows else IMPACT_NONE,
                "date": runs["lifted"],
                "reason": False,
                "rows": runs["lifted_incoming"] + rows,
            }
        reason = REASON_OVERRUN_UNESTIMATED if runs.get("overrun") else REASON_NOT_BEFORE_DATE
        earliest, rows = self._best_arrangement(runs)
        return {"impact": IMPACT_INFEASIBLE, "date": earliest, "reason": reason, "rows": rows}

    @api.model
    def _best_arrangement(self, runs):
        """The earliest date of the runs, with the order's slots and the moves of the run that reaches it: the Ahead
        run, the Lifted run when it is earlier, or the Behind run when neither reaches a date. False and no rows when
        no run does."""
        arrangements = [
            (runs["ahead"], runs["ahead_incoming"] + runs["ahead_rows"]),
            (runs["lifted"], runs.get("lifted_incoming", []) + runs["lifted_rows"]),
        ]
        reached = [arrangement for arrangement in arrangements if arrangement[0]]
        if reached:
            return min(reached, key=lambda arrangement: arrangement[0])
        if runs["behind"]:
            return runs["behind"], runs["incoming"]
        return False, []

    @api.model
    def _impact_of(self, rows):
        if any(row["kind"] in (MOVE_AT_RISK, MOVE_COMMITMENT) for row in rows):
            return IMPACT_RISK
        if rows:
            return IMPACT_SAFE
        return IMPACT_NONE

    @api.model
    def _impact_date(self, run, start):
        """The earliest return date of a run: the day its last test finishes, or the latest subcontracted return, plus
        the safety margin in working days. False when a way has no slot within the planning horizon."""
        if run["missing"]:
            return False
        tests = self.env[MODEL_SAMPLE_TEST]
        days = [run["returned"]] if run["returned"] else []
        if run["finish"]:
            days.append(tests._local_day(run["finish"]))
        if not days:
            return tests._local_day(start)
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
        return self._return_date_after(max(days), margin)

    @api.model
    def _impact_run(self, items, start, ahead, lift=False, with_order=True):
        """Place the held work and the order's tests, as urgent work when ahead, in the order the plan would. Behind, every
        proposed booking holds its slot and every expected test comes first. Ahead, the order goes after urgent and
        pinned work, and the proposed bookings and expected tests that come after it are placed again behind it; with
        lift, so are the department's scheduled bookings that have not started, are not pinned and are not urgent.
        Without the order, only the work Ahead places again is placed, where it would go if the order never came.
        Returns the latest in-house finish, the latest subcontracted return, the ways without a slot, the slot of each
        item, and for each other test placed again, the entry and its slot."""
        input_items = [(key, way.sudo()) for key, way in items]
        departments = self.env[MODEL_DEPARTMENT].browse()
        for _key, way in input_items:
            departments |= way.department_id
        now = fields.Datetime.now()
        order_key = self._order_plan_key(max(start, now), ahead, None)
        proposed, held_items = self._collect_held_work(departments, False, None, None, now)
        proposed_keys = self._department_keys(proposed)
        fixed, trailing = proposed, []
        before_items = held_items
        lifted = self.env[MODEL_MACHINE_BOOKING].sudo().browse()
        if ahead:
            fixed = proposed.filtered(lambda booking: booking.is_pinned or proposed_keys[booking.id] < order_key)
            trailing = [(proposed_keys[booking.id], booking) for booking in proposed - fixed]
            before_items, after_items = [], []
            for item in held_items:
                (before_items if self._held_key(item) < order_key else after_items).append(item)
            trailing += [(self._held_key(item), item) for item in after_items]
            candidates = self._lift_candidates(departments, now)
            if lift:
                lifted = candidates
                lifted_keys = self._department_keys(lifted)
                trailing += [(lifted_keys[booking.id], booking) for booking in lifted]
        trailing.sort(key=lambda pair: pair[0])
        before_items = sorted(before_items, key=self._held_key)
        entries = self._held_entries(before_items)
        way_map = {way.id: way for _test, way, _arrival in held_items}
        order_items = input_items if with_order else []
        for _key, way in order_items:
            if not way.subcontractor_id:
                way_map[way.id] = way
        samples = {}
        for key, way in order_items:
            if way.subcontractor_id:
                continue
            if key not in samples:
                samples[key] = self.env[MODEL_SAMPLE].sudo().new({})
            entries.append((self._virtual_test(way, samples[key]), way, start, None, not ahead))
        order_end = len(entries)
        trailing_refs = []
        for _key, ref in trailing:
            if isinstance(ref, tuple):
                test, way, arrival = ref
                entries.append((test, way, arrival, test.due_date or None, test.priority != "urgent"))
                trailing_refs.append(("test", test, False))
                continue
            test = ref.sample_test_id
            way = self._held_way(test)
            way_map[way.id] = way
            entries.append((test, way, now, test.due_date or None, test.priority != "urgent"))
            trailing_refs.append(("booking", test, ref))
        arrivals = [start, now, *(arrival for _test, _way, arrival in held_items)]
        way_resources, preload = self._build_simulation_preload(
            way_map, fixed, _round_up(now), max(arrivals) + timedelta(days=HORIZON_DAYS), now, lifted
        )
        placed = self._place_entries(entries, fixed, way_resources, preload)
        order_slots = iter(placed[len(before_items) : order_end])
        others = {}
        for index, (_kind, test, booking) in enumerate(trailing_refs, start=order_end):
            others[("booking", booking.id) if booking else ("test", test.id)] = (test, booking, placed[index])
        zone_day = self.env[MODEL_SAMPLE_TEST]._local_day(start)
        finish, returned, missing, slots = False, False, [], []
        for _key, way in order_items:
            if way.subcontractor_id:
                returned = max(returned or date.min, self._date_after_working_days(zone_day, way.turnaround_days))
                continue
            slot = next(order_slots)
            if not slot:
                missing.append(way)
                continue
            slots.append((way, slot))
            ends = slot._planned_finish()
            if ends is not None and (not finish or ends > finish):
                finish = ends
        return {
            "finish": finish,
            "returned": returned,
            "missing": missing,
            "slots": slots,
            "others": others,
            "lifted": lifted,
            "lifted_candidates": bool(ahead and not lift and self._lift_candidates(departments, now)),
        }

    @api.model
    def _held_key(self, item):
        """The plan key of an expected test once its sample arrives, as _collect_held_work orders it."""
        test, _way, arrival = item
        return (
            PRIORITY_RANKS[test.priority or "normal"],
            test.sample_id.request_id.committed_date or date.max,
            arrival,
            test.id,
        )

    @api.model
    def _department_keys(self, bookings):
        """The plan key of each booking's test in its department, by booking id."""
        keys = {}
        for department in bookings.department_id:
            mine = bookings.filtered(lambda booking, department=department: booking.department_id == department)
            by_test = mine.sample_test_id._plan_keys(department)
            keys.update({booking.id: by_test[booking.sample_test_id.id] for booking in mine})
        return keys

    @api.model
    def _lift_candidates(self, departments, now):
        """The scheduled bookings of the departments that may move for urgent work: not started, not pinned and not of
        urgent tests."""
        if not departments:
            return self.env[MODEL_MACHINE_BOOKING].sudo().browse()
        return (
            self.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .search(
                Domain("status", "=", "scheduled")
                & Domain("department_id", "in", departments.ids)
                & Domain("starts_at", ">", now)
                & Domain("is_pinned", "=", False),
                order="starts_at, id",
            )
            .filtered(lambda booking: booking.sample_test_id.priority != "urgent")
        )

    @api.model
    def _incoming_rows(self, run):
        """A row for each slot of the order's own tests in the run."""
        return [
            {
                "kind": MOVE_INCOMING,
                "test": False,
                "booking": False,
                "label": way.display_name,
                "department": way.department_id,
                "before": False,
                "after": (slot.machine_id, slot.starts_at, slot.ends_at),
                "due": False,
            }
            for way, slot in run["slots"]
        ]

    @api.model
    def _impact_rows(self, baseline, ahead):
        """A row for each other test that the ahead run places later than it would go without the order: a scheduled
        booking it moves from its slot, a test it moves past its internal due date when it was in time, or a test it
        shifts and that still finishes in time. A proposed booking or expected test is compared with the baseline run,
        so one whose slot went by without starting is not counted as moved by the order."""
        rows = []
        for ref, (test, booking, slot) in ahead["others"].items():
            previous = baseline["others"].get(ref)
            if booking and (booking.status == "scheduled" or not previous):
                before = (booking.machine_id, booking.starts_at, booking.ends_at)
                before_finish = booking._planned_finish()
            else:
                old = previous[2] if previous else False
                before = (old.machine_id, old.starts_at, old.ends_at) if old else False
                before_finish = old._planned_finish() if old else None
            after_finish = slot._planned_finish() if slot else None
            if after_finish is not None and before_finish is not None and after_finish <= before_finish:
                continue
            if after_finish is None and before_finish is None:
                continue
            due = test.due_date or False
            late = bool(due) and (after_finish is None or after_finish > due)
            was_late = bool(due) and before_finish is not None and before_finish > due
            if booking and booking.status == "scheduled":
                kind = MOVE_COMMITMENT
            elif late and not was_late:
                kind = MOVE_AT_RISK
            else:
                kind = MOVE_SHIFTED
            rows.append(
                {
                    "kind": kind,
                    "test": test,
                    "booking": booking,
                    "label": test.display_name,
                    "department": booking.department_id if booking else test._testing_department(),
                    "before": before,
                    "after": (slot.machine_id, slot.starts_at, slot.ends_at) if slot else False,
                    "due": due,
                }
            )
        return rows
