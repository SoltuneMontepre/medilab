from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_STEP,
    MODEL_TESTING_METHOD_STEP,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test_step as SampleTestStepBase
else:
    SampleTestStepBase = object


# Nhật Ký Bước Thử Nghiệm: what the tester did in each step of the testing method of a sample test.
class SampleTestStep(models.Model, SampleTestStepBase):
    _name = MODEL_SAMPLE_TEST_STEP
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Sample Test Step"
    _order = "sample_test_id, sequence, id"
    _permission_actions = ("create", "edit")

    if not TYPE_CHECKING:
        # The sample test the step is done for.
        sample_test_id = fields.Many2one(MODEL_SAMPLE_TEST, required=True, ondelete="cascade", index=True)
        # The step of the testing method that is followed.
        method_step_id = fields.Many2one(MODEL_TESTING_METHOD_STEP, required=True, ondelete="restrict")
        # Step number, copied from the method step so the steps keep their order.
        sequence = fields.Integer(related="method_step_id.sequence", store=True)
        # What to do in the step, from the method step.
        instruction = fields.Text(related="method_step_id.instruction")
        # Minutes the step takes, from the method step.
        duration_minutes = fields.Integer(related="method_step_id.duration_minutes", string="Minutes")
        # Where the step is done, from the method step.
        location_id = fields.Many2one(related="method_step_id.location_id")
        # True when the tester ticked the step as done.
        done = fields.Boolean()
        # When the step was ticked as done.
        done_at = fields.Datetime(readonly=True)
        # The person who ticked the step as done.
        done_by_id = fields.Many2one(MODEL_PERSON, readonly=True)

    _step_unique = models.Constraint(
        "UNIQUE(sample_test_id, method_step_id)", "A step is logged once for a sample test."
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("done"):
                vals.update(self._done_values(True))
        return super().create(vals_list)

    def write(self, vals):
        if "done" in vals:
            vals = {**vals, **self._done_values(vals["done"])}
        return super().write(vals)

    def action_toggle_done(self):
        """Tick the step as done, or untick it."""
        for step in self:
            step.done = not step.done

    def _done_values(self, done):
        """Who ticked the step and when, or nothing once it is unticked."""
        if not done:
            return {"done_at": False, "done_by_id": False}
        return {"done_at": fields.Datetime.now(), "done_by_id": self.env[MODEL_PERSON]._current().id}
