from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultStandardsBase
else:
    TestResultStandardsBase = object


# Kết Quả Thử Nghiệm: the standards the result was measured and compared under, from its own copy.
class TestResultStandards(models.Model, TestResultStandardsBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # The method, accreditation, regulation limit, LOD and LOQ of the result's copy, with their warnings.
        standards_html = fields.Html(string="Standards", compute="_compute_standards_html", sanitize=False)

    @api.depends_context("lang")
    @api.depends(
        "sample_test_id", "parameter_method_id", "lod", "loq", "unit_id", "limit_min", "limit_max", "limit_text"
    )
    def _compute_standards_html(self):
        for result in self:
            test = result.sudo().sample_test_id
            result.standards_html = test._standards_markup(test._standards(result)) if test else False
