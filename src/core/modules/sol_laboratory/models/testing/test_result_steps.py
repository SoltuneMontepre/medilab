from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultStepsBase
else:
    TestResultStepsBase = object


# Kết Quả Thử Nghiệm: shows how far the tester got through the steps of the method.
class TestResultSteps(models.Model, TestResultStepsBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # How many steps of the sample test's method are ticked, such as "3 of 5 steps done".
        step_progress = fields.Char(related="sample_test_id.step_progress")
