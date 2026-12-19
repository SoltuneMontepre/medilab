from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_SAMPLE_TEST_STEP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestChecklistBase
else:
    SampleTestChecklistBase = object


# Chỉ Tiêu Của Mẫu: the tester ticks off the steps of the testing method as they are done.
class SampleTestChecklist(models.Model, SampleTestChecklistBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # The steps of the testing method with what the tester did in each.
        step_log_ids = fields.One2many(MODEL_SAMPLE_TEST_STEP, "sample_test_id", string="Steps Done")
        # How many of the steps are ticked, such as "3 of 5 steps done"; empty when the test has no logged steps.
        step_progress = fields.Char(compute="_compute_step_progress")

    @api.depends("step_log_ids.done")
    def _compute_step_progress(self):
        for test in self:
            steps = test.step_log_ids
            test.step_progress = (
                self.env._("%(done)s of %(total)s steps done", done=len(steps.filtered("done")), total=len(steps))
                if steps
                else False
            )

    def _sync_step_log(self):
        """Log each step of the test's testing method that is not logged yet, so the tester can tick it off."""
        for test in self.sudo():
            logged = test.step_log_ids.method_step_id
            missing = test._steps_method().step_ids - logged
            if missing:
                test.write(
                    {"step_log_ids": [(0, 0, {"method_step_id": step.id}) for step in missing.sorted("sequence")]}
                )

    def action_open_step_log(self):
        """Open the steps of the test to tick them off and note what was done."""
        self.ensure_one()
        self._sync_step_log()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Steps of %s", self.display_name),
            "res_model": MODEL_SAMPLE_TEST_STEP,
            "view_mode": "list",
            "views": [(self.env.ref("sol_laboratory.view_medilab_sample_test_step_list").id, "list")],
            "domain": [("sample_test_id", "=", self.id)],
            "target": "new",
        }
