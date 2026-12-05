from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultConclusionBase
else:
    TestResultConclusionBase = object


# Kết Quả Thử Nghiệm: the form suggests the conclusion from the regulation limit; the tester decides.
class TestResultConclusion(models.Model, TestResultConclusionBase):
    _inherit = MODEL_TEST_RESULT

    @api.onchange("value", "value_text")
    def _onchange_suggest_conclusion(self):
        """Suggest pass or fail when a value is entered against a numeric limit, or insufficient basis when the limit is
        missing, only while the tester has chosen no conclusion."""
        for result in self:
            if result.conclusion or not result.comparison_requested or not result.can_assess_conclusion:
                continue
            if result.limit_missing:
                result.conclusion = "insufficient"
                continue
            empty = result.value is False or result.value is None
            if empty or not (result.limit_min_set or result.limit_max_set):
                continue
            too_low = result.limit_min_set and result.value < result.limit_min
            too_high = result.limit_max_set and result.value > result.limit_max
            result.conclusion = "fail" if too_low or too_high else "pass"
