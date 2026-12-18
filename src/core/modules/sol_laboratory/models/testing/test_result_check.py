import statistics
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import float_compare, formatLang

from odoo.addons.sol_laboratory.constants.approvals import STATE_APPROVED, STATE_NONE, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_TEST_RESULT,
    MODEL_WORKFLOW_CONFIRMATION,
)
from odoo.addons.sol_laboratory.services.number_text import plain_digits, plain_number
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultCheckBase
else:
    TestResultCheckBase = object

# Values and limits are compared to this many decimals, so a value exactly on the margin, such as 0.009 against 0.01
# with a 10% margin, is not pushed past it by floating-point rounding.
COMPARE_DIGITS = 12


def compare(first: float, second: float) -> int:
    return float_compare(first, second, precision_digits=COMPARE_DIGITS)


# Kết Quả Thử Nghiệm: the sanity check of a numeric result before it is sent, against the approved results of its way of
# testing on its sample type, whoever the customer, and against its regulation limit.
class TestResultCheck(models.Model, TestResultCheckBase):
    _name = MODEL_TEST_RESULT
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # Why the sanity check found the value unusual when it was sent, in each language, shown to the approver; empty
        # when nothing was found.
        check_warning = fields.Text(string="Sent With Warning", readonly=True, copy=False, translate=True)
        # Why the sanity check finds the value unusual now, shown to the tester before sending; empty once it is sent.
        check_preview = fields.Text(string="Warning", compute="_compute_check_preview")
        # The recorded measurement at its original precision, with its unit when numeric.
        measurement_display = fields.Char(string="Measured Result", compute="_compute_measurement_display")
        # The copied regulation limit and its unit on one line; empty without a limit.
        limit_display = fields.Char(string="Regulation Limit", compute="_compute_limit_display")
        # The mean of approved results for the way and sample type plus or minus the allowed standard deviations.
        usual_range = fields.Char(compute="_compute_usual_range")
        # True when the numeric value is outside the usual range.
        outside_usual_range = fields.Boolean(compute="_compute_usual_range")
        # True when the value is beyond the copied limit, or the result is assessed as fail.
        outside_limit = fields.Boolean(compute="_compute_outside_limit")
        # True when the numeric value was compared with a numeric limit in a convertible unit and meets it, or the result
        # is assessed as pass; a text limit or a limit in a unit that does not convert is never shown as met.
        within_limit = fields.Boolean(compute="_compute_outside_limit")
        # The regulation and the place in it that set the copied limit, such as "QCVN 01-1:2024/BYT, Article 4, item 17".
        limit_basis = fields.Char(string="Set By", compute="_compute_limit_basis")

    @api.depends("value", "value_text", "value_decimals", "status", "parameter_method_id", "sample_type_id")
    @api.depends_context("lang")
    def _compute_check_preview(self):
        for result in self:
            warnings = result._check_warnings() if result.status == STATE_NONE else []
            result.check_preview = "\n".join(warnings) or False

    @api.depends(
        "limit_min_set", "limit_max_set", "limit_min", "limit_max", "limit_decimals", "limit_text", "limit_unit_id"
    )
    @api.depends_context("lang")
    def _compute_limit_display(self):
        for result in self:
            limit = result._limit_range(self.env) or result.limit_text or ""
            unit = result.sudo().limit_unit_id.name if limit and not result.limit_text else ""
            result.limit_display = " ".join(part for part in (limit, unit) if part) or False

    @api.depends(
        "value",
        "value_text",
        "conclusion",
        "comparison_requested",
        "limit_min",
        "limit_max",
        "limit_unit_id",
        "unit_id",
    )
    def _compute_outside_limit(self):
        for result in self:
            result.outside_limit = result.conclusion == "fail" or bool(result._outside_limits())
            compared = (
                result.comparison_requested
                and not result.value_text
                and result.value is not False
                and bool(result._converted_limits())
            )
            result.within_limit = not result.outside_limit and (result.conclusion == "pass" or compared)

    @api.depends("regulation_id", "limit_clause", "limit_display")
    @api.depends_context("lang")
    def _compute_limit_basis(self):
        for result in self:
            parts = (result.sudo().regulation_id.code, result.limit_clause) if result.limit_display else ()
            result.limit_basis = ", ".join(part for part in parts if part) or False

    @api.depends("value", "value_text", "value_decimals", "unit_id")
    @api.depends_context("lang")
    def _compute_measurement_display(self):
        for result in self:
            if result.value_text:
                result.measurement_display = result.value_text
            elif result.value is not False:
                result.measurement_display = result._shown_value()
            else:
                result.measurement_display = False

    def _review_measurement(self) -> str:
        self.ensure_one()
        name = self.display_name or ""
        value = self.measurement_display
        return f"{name}\n{value}" if value else name

    def web_save(self, vals, specification, next_id=None):
        results = self or self.new(self.default_get(["value", "value_text"]))
        for result in results:
            value = vals.get("value", result.value)
            value_text = vals.get("value_text", result.value_text)
            if (value is False or value is None) and not (value_text or "").strip():
                raise UserError(self.env._("Enter the result as a number or as a text."))
        return super().web_save(vals, specification, next_id=next_id)

    def action_request_sign(self):
        if not self.env.context.get("review_signature"):
            return super().action_request_sign()
        self.ensure_one()
        self._check_signable()
        if self.status == STATE_NONE:
            effect = self.env._("Signing sends this result for approval and completes your testing task.")
            warning = self.check_preview
        else:
            effect = self.env._("Signing records your approval of this result.")
            warning = self.check_warning
        summary = f"{self._review_measurement()}\n\n{effect}"
        return self.env[MODEL_SIGNING_CONFIRMATION]._open_review(self, summary, warning)

    def action_withdraw(self):
        if not self.env.context.get("review_retraction"):
            return super().action_withdraw()
        self.ensure_one()
        if self.status != STATE_REQUESTED:
            raise UserError(self.env._("Only a result awaiting approval can be retracted."))
        self._approval_check_withdraw()
        effect = self.env._("Retracting withdraws your signature, returns the result to draft and reopens testing.")
        return self.env[MODEL_WORKFLOW_CONFIRMATION]._open(
            self.env._("Withdraw"),
            f"{self._review_measurement()}\n\n{effect}",
            result_id=persisted_id(self),
            warning=self.check_warning,
        )

    def _send_from_portal(self):
        self._save_check_warning()
        return super()._send_from_portal()

    def _save_check_warning(self):
        """Keep the warnings found when the result goes for approval on it, in each language, for the approver."""
        self.ensure_one()
        warnings = in_every_language(self.env, lambda lang: "\n".join(self.with_context(lang=lang)._check_warnings()))
        self.sudo().write({"check_warning": warnings if any(warnings.values()) else False})

    def action_sign(self):
        self.ensure_one()
        if (
            self.status in (STATE_NONE, STATE_REQUESTED)
            and self.conclusion == "pass"
            and not self.value_text
            and self._outside_limits()
        ):
            raise UserError(
                self.env._(
                    "%(value)s is outside the regulation limit, so it cannot pass; assess it as fail or "
                    "insufficient basis.",
                    value=self._shown_value(),
                )
            )
        if self.status == STATE_NONE:
            # The warnings found when the result is sent stay on it for the approver; sending it is the tester's call.
            self._save_check_warning()
        return super().action_sign()

    def _check_warnings(self) -> list[str]:
        """Why the numeric result is unusual: far from the approved results of its way of testing on its sample type,
        or close to its regulation limit. A text result, or one without a value yet, is not checked. The warnings never
        name a customer or a sample."""
        self.ensure_one()
        if self.value_text or self.value is False:
            return []
        return [warning for warning in (self._spread_warning(), *self._limit_warnings()) if warning]

    @api.depends("value", "value_text", "value_decimals", "unit_id", "parameter_method_id", "sample_type_id")
    @api.depends_context("lang")
    def _compute_usual_range(self):
        for result in self:
            spread = result._spread()
            if not spread:
                result.usual_range = result.outside_usual_range = False
                continue
            mean, allowed, _count = spread
            digits = result.value_decimals
            low, high = (formatLang(self.env, bound, digits=digits) for bound in (mean - allowed, mean + allowed))
            unit = result.sudo().unit_id.name
            result.usual_range = self.env._(
                "%(low)s – %(high)s%(unit)s", low=low, high=high, unit=f" {unit}" if unit else ""
            )
            numeric = not result.value_text and result.value is not False
            result.outside_usual_range = numeric and abs(result.value - mean) > allowed

    def _spread(self):
        """The mean of the approved results of the way of testing on the sample type, the distance from it the allowed
        standard deviations give, and how many results there are; None with fewer than the minimum to compare."""
        result = self.sudo()
        if not result.parameter_method_id or not result.sample_type_id:
            return None
        settings = self.env[MODEL_RES_CONFIG_SETTINGS]
        # The results of every customer are compared; only their mean and count are shown.
        approved = result.search_fetch(
            Domain("parameter_method_id", "=", result.parameter_method_id.id)
            & Domain("sample_type_id", "=", result.sample_type_id.id)
            & Domain("status", "=", STATE_APPROVED)
            & Domain("is_replaced", "=", False)
            & Domain("value_text", "=", False)
            & Domain("id", "!=", self._origin.id),
            ["value"],
        )
        if len(approved) < max(settings._get_parameter("result_check_minimum_count"), 2):
            return None
        values = approved.mapped("value")
        deviations = settings._get_parameter("result_check_deviations")
        return statistics.fmean(values), deviations * statistics.stdev(values), len(values)

    def _spread_warning(self) -> str:
        """The warning of a value further from the mean of the approved results than the spread allowed; empty with
        fewer approved results than the minimum to compare."""
        spread = self._spread()
        if not spread or abs(self.value - spread[0]) <= spread[1]:
            return ""
        mean, _allowed, count = spread
        deviations = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("result_check_deviations")
        return self.env._(
            "%(value)s is more than %(deviations)s standard deviations from %(mean)s, the mean of the %(count)s "
            "approved results of this way of testing on this sample type.",
            value=self._shown_value(),
            deviations=plain_number(self.env, deviations),
            mean=self._with_unit(mean, self.value_decimals, self.unit_id),
            count=count,
        )

    def _limit_warnings(self) -> list[str]:
        """The warnings of a value outside its copied regulation minimum or maximum, or within the margin of one."""
        if not self.comparison_requested:
            return []
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("result_check_limit_margin_percent")
        unit = self.sudo().limit_unit_id or self.sudo().unit_id
        outside = self._outside_limits()
        warnings = []
        for side, limit, converted in self._converted_limits():
            shown = {
                "value": self._shown_value(),
                "limit": self._with_unit(limit, self.limit_decimals or plain_digits(limit), unit),
            }
            if side in outside:
                message = (
                    self.env._("%(value)s is below the regulation limit %(limit)s.", **shown)
                    if side == "min"
                    else self.env._("%(value)s is above the regulation limit %(limit)s.", **shown)
                )
                warnings.append(message)
            elif compare(abs(self.value - converted), margin / 100 * abs(converted)) <= 0:
                warnings.append(
                    self.env._(
                        "%(value)s is within %(margin)s%% of the regulation limit %(limit)s.",
                        margin=plain_number(self.env, margin),
                        **shown,
                    )
                )
        return warnings

    def _converted_limits(self):
        """The copied minimum and maximum that are set and convert to the result's unit, as (side, limit, limit in the
        result's unit)."""
        limits = []
        sides = (("min", self.limit_min_set, self.limit_min), ("max", self.limit_max_set, self.limit_max))
        for side, is_set, limit in sides:
            converted = self._in_result_unit(limit) if is_set else None
            if converted is not None:
                limits.append((side, limit, converted))
        return limits

    def _outside_limits(self) -> set[str]:
        """The sides, min or max, of the copied limit that the numeric value is beyond; empty outside the requested
        comparison, for a text result or without a value."""
        if not self.comparison_requested or self.value_text or self.value is False:
            return set()
        return {
            side
            for side, _limit, converted in self._converted_limits()
            if compare(self.value, converted) == (-1 if side == "min" else 1)
        }

    def _in_result_unit(self, limit):
        """The copied limit in the result's unit; None when its unit does not convert to the result's."""
        limit_unit, unit = self.sudo().limit_unit_id, self.sudo().unit_id
        if not limit_unit or not unit or limit_unit == unit:
            return limit
        if limit_unit.category_id != unit.category_id:
            return None
        return limit * limit_unit.factor / unit.factor

    def _shown_value(self):
        """The value with its unit and at least the decimals it was measured with, so a value close to a limit is not
        rounded onto it."""
        return self._with_unit(self.value, max(self.value_decimals, plain_digits(self.value)), self.unit_id)

    def _with_unit(self, number, digits, unit):
        shown = formatLang(self.env, number, digits=digits, rounding_method="HALF-UP")
        return f"{shown} {unit.sudo().name}" if unit else shown
