from typing import TYPE_CHECKING

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.results import KIND_BELOW_LOQ, KIND_DESCRIPTIVE, KIND_NOT_DETECTED

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultConclusionBase
else:
    TestResultConclusionBase = object

ASSESSMENTS = [
    ("pass", "Pass"),
    ("fail", "Fail"),
    ("insufficient", "Insufficient Basis"),
    ("review", "Needs Assessment"),
]


# Kết Quả Thử Nghiệm: the system assesses the value against the regulation limit; the laboratory concludes, and
# departs from the assessment only with a reason.
class TestResultConclusion(models.Model, TestResultConclusionBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # What the system finds when the value is compared with the copied regulation limit: pass or fail for a numeric
        # value against a numeric limit, insufficient basis when there is no usable limit, and needs assessment for a
        # result below the LOQ, not detected or described, or a value below the LOD or LOQ; empty outside the requested
        # comparison. The laboratory's conclusion never overwrites it.
        system_assessment = fields.Selection(ASSESSMENTS, compute="_compute_system_assessment", store=True)
        # Why the laboratory concluded differently from the system's assessment.
        conclusion_reason = fields.Text()
        # True when the conclusion differs from a pass, fail or insufficient basis the system assessed.
        conclusion_overridden = fields.Boolean(compute="_compute_conclusion_overridden")
        # How the result and its conclusion read on the report, shown to the tester while concluding.
        conclusion_preview = fields.Html(compute="_compute_conclusion_preview", sanitize=False)
        # What the value says about detection: not detected below the LOD, detected but not quantifiable below the LOQ.
        detection_note = fields.Char(compute="_compute_detection_note")

    @api.depends(
        "value",
        "result_kind",
        "lod",
        "loq",
        "unit_id",
        "comparison_requested",
        "limit_min",
        "limit_max",
        "limit_text",
        "limit_unit_id",
        "limit_missing",
    )
    def _compute_system_assessment(self):
        for result in self:
            if not result.comparison_requested:
                result.system_assessment = False
            elif result.limit_missing:
                result.system_assessment = "insufficient"
            elif result.result_kind in (KIND_BELOW_LOQ, KIND_NOT_DETECTED, KIND_DESCRIPTIVE) or (
                result._is_measured() and result._below_threshold()
            ):
                result.system_assessment = "review"
            elif not result._is_measured():
                result.system_assessment = False
            elif not result._converted_limits():
                result.system_assessment = "review" if result.limit_text else "insufficient"
            else:
                result.system_assessment = "fail" if result._outside_limits() else "pass"

    def write(self, vals):
        """A draft result whose value or kind changes loses the text and the conclusion given for what it reported
        before, unless the same save gives them again, so a changed result is assessed again."""
        changed = self.browse()
        if "value" in vals:
            changed = self.filtered(
                lambda result: result.status == STATE_NONE and not self._same_value(result.value, vals["value"])
            )
        if "result_kind" in vals:
            changed |= self.filtered(
                lambda result: (
                    result.status == STATE_NONE and (result.result_kind or False) != (vals["result_kind"] or False)
                )
            )
        stale = {
            field: False
            for field in ("value_text", "conclusion", "conclusion_reason")
            if field not in vals and any(changed.mapped(field))
        }
        written = super().write(vals)
        if stale:
            changed.sudo().write(stale)
        return written

    @staticmethod
    def _same_value(before, after):
        entered = [value is not False and value is not None for value in (before, after)]
        return entered[0] == entered[1] and (not entered[0] or float_compare(before, after, precision_digits=12) == 0)

    @api.depends("conclusion", "system_assessment")
    def _compute_conclusion_overridden(self):
        for result in self:
            result.conclusion_overridden = bool(
                result.conclusion
                and result.system_assessment in ("pass", "fail", "insufficient")
                and result.conclusion != result.system_assessment
            )

    @api.depends("value", "result_kind", "lod", "loq")
    def _compute_detection_note(self):
        for result in self:
            note = False
            if result.result_kind != KIND_DESCRIPTIVE and result.value is not False and result.value is not None:
                if result.lod and result.value < result.lod:
                    note = self.env._("Not detected: below the detection limit (LOD)")
                elif result.loq and result.value < result.loq:
                    note = self.env._("Detected but not reliably quantified: below the quantification limit (LOQ)")
            result.detection_note = note

    @api.depends(
        "conclusion",
        "value",
        "result_kind",
        "value_text",
        "value_decimals",
        "unit_id",
        "comparison_requested",
        "limit_display",
        "regulation_id",
    )
    @api.depends_context("lang")
    def _compute_conclusion_preview(self):
        for result in self:
            shown = result.measurement_display
            if not shown:
                result.conclusion_preview = False
                continue
            row = Markup("<div><strong>{}</strong> {}</div>").format(self.env._("Result"), shown)
            if result.comparison_requested and result.limit_display:
                row += Markup("<div><strong>{}</strong> {}</div>").format(self.env._("Limit"), result.limit_display)
            code = result.sudo().regulation_id.code or ""
            wording = {
                "pass": self.env._("Meets %s", code),
                "fail": self.env._("Does not meet %s", code),
                "insufficient": self.env._("Insufficient basis to conclude against %s", code),
            }.get(result.conclusion or "")
            if not result.comparison_requested:
                wording = self.env._("Reported without a conclusion: outside the requested comparison")
            elif not wording:
                wording = self.env._("Choose a conclusion to see it")
            labels = dict(result._fields["conclusion"]._description_selection(self.env))
            if result.comparison_requested and result.conclusion:
                row += Markup("<div><strong>{}</strong> {}</div>").format(
                    self.env._("Conclusion"), labels[result.conclusion]
                )
            result.conclusion_preview = row + Markup("<div class='text-muted'>{}</div>").format(wording)

    @api.onchange("value", "result_kind", "value_text")
    def _onchange_suggest_conclusion(self):
        """Follow the system's assessment while the laboratory has given no reason for departing from it."""
        for result in self:
            if result.conclusion_reason or not result.can_assess_conclusion:
                continue
            if result.system_assessment in ("pass", "fail", "insufficient"):
                result.conclusion = result.system_assessment
            elif not result.comparison_requested:
                continue

    def _check_conclusion_reason(self):
        """A conclusion that departs from the system's assessment needs a reason."""
        for result in self:
            if result.conclusion_overridden and not (result.conclusion_reason or "").strip():
                raise UserError(
                    self.env._(
                        "The system assessed %(value)s as %(assessment)s; give the reason for concluding otherwise.",
                        value=result.measurement_display,
                        assessment=dict(ASSESSMENTS)[result.system_assessment or ""],
                    )
                )
