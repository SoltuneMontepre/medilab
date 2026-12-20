from typing import TYPE_CHECKING

from odoo import api, fields, models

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
        # What the tester did in each step of the sample test's method.
        step_log_ids = fields.One2many(related="sample_test_id.step_log_ids")

    @api.model_create_multi
    def create(self, vals_list):
        results = super().create(vals_list)
        results._tick_all_steps()
        return results

    def write(self, vals):
        written = super().write(vals)
        if {"value", "result_kind", "value_text"} & set(vals):
            self._tick_all_steps()
        return written

    def _tick_all_steps(self):
        """Entering a result means the steps of the method were done, so the ones not ticked yet are ticked.

        A subcontractor's result has no steps: the lab did not do them.
        """
        for test in self.sudo().sample_test_id:
            if test.dispatch_ids.filtered(lambda dispatch: dispatch.status != "cancelled"):
                continue
            test._sync_step_log()
            test.step_log_ids.filtered(lambda step: not step.done).write({"done": True})
