from datetime import date
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL
from odoo.tools.misc import format_date

from odoo.addons.sol_laboratory.constants.feasibility import (
    ANSWER_NO,
    ANSWER_UNKNOWN,
    ANSWER_YES,
    CAUSE_NO_DURATION,
    CAUSE_NO_USABLE_MACHINE,
    CAUSE_NOBODY_AUTHORIZED,
    CAUSE_NOT_APPLICABLE,
    CAUSE_SUBCONTRACTOR,
    PERFORM_REASONS,
    REASON_CANNOT_PERFORM_YET,
    REASON_DATE_PASSED,
    REASON_LAB_DATA_INCOMPLETE,
    REASON_NO_EQUIPMENT,
    REASON_NOT_BEFORE_DATE,
    REASON_ORDER_INCOMPLETE,
    REASON_OVERRUN_UNESTIMATED,
    REASON_SUBCONTRACTOR_UNAVAILABLE,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_METHOD,
    MODEL_QUALITY_REGISTRATION,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import HELD_INDEFINITELY, held_past_end

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_request as TestRequestFeasibilityBase
else:
    TestRequestFeasibilityBase = object


# Yêu Cầu Thử Nghiệm: whether the laboratory can perform an order's tests, and finish them by a date. It only reads.
class TestRequestFeasibility(models.Model, TestRequestFeasibilityBase):
    _inherit = MODEL_TEST_REQUEST

    @api.model
    def _lock_departments(self, departments):
        """Write the rows of the departments before checking work of theirs that a confirmation then holds. Two
        transactions do not see each other's held work, so each could take the last place; the later one fails on a
        concurrent update, which retries its request on what the first committed."""
        if departments:
            self.env.cr.execute(
                SQL(
                    "UPDATE %s SET write_date = write_date WHERE id IN %s",
                    SQL.identifier(self.env[MODEL_DEPARTMENT]._table),
                    tuple(sorted(departments.ids)),
                )
            )

    @api.model
    def _feasibility(self, items, start, answer_date, urgent=False, exclude=None, order_date=None):
        """Whether the laboratory can perform a test for each item, (sample key, way of testing, sample type), and
        finish them all by the internal due date of answer_date, the expected return date the order answers for, when
        the samples arrive at start. The tests are placed as the plan would place them, after the work it holds
        before work of order_date, the expected return date the order will carry, answer_date when not given.

        Returns can_perform and in_time, each yes, no or unknown with its reason group when not yes, the causes of
        can_perform's reason group, the earliest date the laboratory can return the results or False, the number of
        tests that print without the accreditation mark or the mark of a registration or designation, and for each
        item its reason groups and slot. Nothing names a machine, a parameter, a tester or a time."""
        today = fields.Date.context_today(self)
        details = []
        perform = set()
        causes = {}
        for key, way, sample_type in items:
            unavailable = way._unavailable_reasons(sample_type)
            reasons = [code for code, _cause, _message in unavailable]
            perform.update(reasons)
            for code, cause, _message in unavailable:
                causes.setdefault(code, {})[cause] = True
            details.append({"key": key, "way": way, "reasons": reasons, "slot": None})
        missing_turnaround = any(way.subcontractor_id and not way.sudo().turnaround_days for _key, way, _t in items)
        result = {
            "can_perform": ANSWER_YES,
            "can_perform_reason": False,
            "can_perform_causes": [],
            "in_time": ANSWER_YES,
            "in_time_reason": False,
            "earliest_date": False,
            "unmarked": self._unmarked_count(items),
            "items": details,
        }
        if perform:
            reason = next(code for code in PERFORM_REASONS if code in perform)
            result.update(
                can_perform=ANSWER_NO,
                can_perform_reason=reason,
                can_perform_causes=list(causes[reason]),
                in_time=ANSWER_UNKNOWN,
            )
            return result
        if missing_turnaround:
            result.update(in_time=ANSWER_UNKNOWN, in_time_reason=REASON_LAB_DATA_INCOMPLETE)
            return result
        simulated = self._simulate_items(
            [(key, way) for key, way, _sample_type in items],
            start,
            urgent=urgent,
            exclude=exclude,
            answer_date=answer_date if order_date is None else order_date,
        )
        for detail, slot in zip(details, simulated["slots"], strict=True):
            detail["slot"] = slot
        result["earliest_date"] = self._earliest_simulated_return(simulated)
        if answer_date and answer_date < today:
            result.update(in_time=ANSWER_NO, in_time_reason=REASON_DATE_PASSED)
        elif simulated["missing"] and self._held_without_estimate([way for _key, way, _sample_type in items]):
            result.update(in_time=ANSWER_UNKNOWN, in_time_reason=REASON_OVERRUN_UNESTIMATED, earliest_date=False)
        elif simulated["missing"] or not self._finishes_by(simulated, answer_date):
            result.update(in_time=ANSWER_NO, in_time_reason=REASON_NOT_BEFORE_DATE)
        return result

    @api.model
    def _held_without_estimate(self, ways):
        """True when a measurement past its end holds a machine of the ways' methods and no estimate of its end is
        approved, so no date can be offered for them yet."""
        methods = self.env[MODEL_PARAMETER_METHOD].concat(ways).sudo().method_id
        machines = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "in", methods.ids)]).machine_id
        if not machines:
            return False
        now = fields.Datetime.now()
        held = (
            self.env[MODEL_MACHINE_BOOKING].sudo().search(Domain("machine_id", "in", machines.ids) & held_past_end(now))
        )
        return any(
            held.filtered(lambda booking, machine=machine: booking.machine_id == machine)._held_until(now)
            == HELD_INDEFINITELY
            for machine in held.machine_id
        )

    @api.model
    def _feasibility_reason_text(self, code, earliest_date=None):
        """What Sales sees for a reason group: what the order lacks and what to do, never a machine, a parameter, a
        tester or a time."""
        _ = self.env._
        if code == REASON_NOT_BEFORE_DATE:
            if isinstance(earliest_date, date):
                return _(
                    "The laboratory cannot finish before the promised date; it can return the results on %s. Offer "
                    "the customer that date.",
                    format_date(self.env, earliest_date),
                )
            return _("The laboratory cannot finish before the promised date. Ask the head of department.")
        texts = {
            REASON_NO_EQUIPMENT: _(
                "No suitable equipment at present. Ask the head of department, or revise the quotation."
            ),
            REASON_CANNOT_PERFORM_YET: _(
                "A test cannot be performed yet. Ask the head of department, or revise the quotation."
            ),
            REASON_SUBCONTRACTOR_UNAVAILABLE: _(
                "The subcontractor cannot take a test at present. Choose another way of testing."
            ),
            REASON_DATE_PASSED: _("The promised date has passed. Agree a new date with the customer."),
            REASON_ORDER_INCOMPLETE: _(
                "The order is incomplete: give every line a sample type and a way of testing, and the pickup day."
            ),
            REASON_LAB_DATA_INCOMPLETE: _("The laboratory's data is incomplete. Ask the administrator."),
            REASON_OVERRUN_UNESTIMATED: _(
                "A machine the order needs is held by a measurement past its time, and the laboratory has not "
                "estimated when it ends. Ask the head of department."
            ),
        }
        return texts.get(code, False)

    @api.model
    def _feasibility_cause_text(self, cause):
        """What Sales sees for a cause of Can be performed: what exactly is missing, never a machine, a parameter or a
        tester."""
        _ = self.env._
        texts = {
            CAUSE_NOT_APPLICABLE: _("A way of testing on the order does not apply to its sample type."),
            CAUSE_NOBODY_AUTHORIZED: _("Nobody in the testing department is authorized for a test of the order yet."),
            CAUSE_NO_DURATION: _("A test of the order has no testing time set yet, so it cannot be scheduled."),
            CAUSE_NO_USABLE_MACHINE: _("No machine for a test of the order is in use with a valid calibration."),
            CAUSE_SUBCONTRACTOR: _("The subcontractor of a test is archived or its accreditation has expired."),
        }
        return texts.get(cause, False)

    @api.model
    def _earliest_simulated_return(self, simulated):
        """The earliest return date of a simulation: its latest finish, or its latest subcontracted return, plus the
        safety margin in working days; False when a test has no slot within the planning horizon."""
        if simulated["missing"]:
            return False
        tests = self.env[MODEL_SAMPLE_TEST]
        days = [simulated["returned"]] if simulated["returned"] else []
        if simulated["finish"]:
            days.append(tests._local_day(simulated["finish"]))
        if not days:
            return False
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
        return self._return_date_after(max(days), margin)

    @api.model
    def _finishes_by(self, simulated, answer_date):
        """True when every test of the simulation finishes by the internal due date of answer_date."""
        if not answer_date:
            return True
        tests = self.env[MODEL_SAMPLE_TEST]
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
        due_day = self._working_days_before(answer_date, margin) if margin else answer_date
        due = tests._end_of_day(due_day)
        finish = simulated["finish"]
        returned = simulated["returned"]
        return (not finish or finish <= due) and (not returned or returned <= due_day)

    @api.model
    def _unmarked_count(self, items):
        """How many of the tests print without the laboratory's accreditation mark or the mark of the registration or
        designation of their way: outside the accreditation scope, or with a registration that has expired."""
        today = fields.Date.context_today(self)
        ways = self.env[MODEL_PARAMETER_METHOD].concat(way for _key, way, _sample_type in items)
        registrations = (
            self.env[MODEL_QUALITY_REGISTRATION]
            .sudo()
            .search_fetch([("parameter_method_ids", "in", ways.ids)], ["parameter_method_ids", "valid_until"])
        )
        count = 0
        for _key, way, sample_type in items:
            way = way.sudo()
            outside = not way.subcontractor_id and not way._applicability(sample_type).is_accredited
            own = registrations.filtered(lambda registration, way=way: way in registration.parameter_method_ids)
            expired = bool(own) and all(
                registration.valid_until and registration.valid_until < today for registration in own
            )
            count += bool(outside or expired)
        return count
