from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_LOCATION,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_TESTING_METHOD,
    MODEL_TESTING_METHOD_STEP,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_testing_method_step as TestingMethodStepBase
else:
    TestingMethodStepBase = object


# Bước Phương Pháp Thử
class TestingMethodStep(models.Model, TestingMethodStepBase):
    _name = MODEL_TESTING_METHOD_STEP
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Testing Method Step"
    _order = "method_id, sequence"
    _permission_actions = ("create", "edit", "delete")
    # step_number is an editable alias of the stored, audited sequence field.
    _audit_exclude = ("step_number",)

    if not TYPE_CHECKING:
        # The testing method the step belongs to.
        method_id = fields.Many2one(MODEL_TESTING_METHOD, string="Testing Method", required=True, ondelete="cascade")
        # Step number; steps are shown in this order.
        sequence = fields.Integer(string="Step", required=True)
        # Editable copy of the step number shown beside the drag handle.
        step_number = fields.Integer(related="sequence", string="Step", readonly=False)
        # Minutes the step takes.
        duration_minutes = fields.Integer(string="Minutes", required=True)
        # What to do in the step.
        instruction = fields.Text(required=True, translate=True)
        # Remark on the step, such as a precaution.
        note = fields.Text(translate=True)
        # Where the step is done, such as a fume hood or a water point.
        location_id = fields.Many2one(MODEL_LOCATION, string="Location", ondelete="restrict", index=True)

    _method_sequence_unique = models.Constraint(
        "UNIQUE(method_id, sequence)", "Two steps of a testing method cannot have the same number."
    )
    _sequence_positive = models.Constraint("CHECK(sequence > 0)", "A step number must be 1 or more.")
    _duration_positive = models.Constraint("CHECK(duration_minutes > 0)", "A step takes at least one minute.")

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if "sequence" in fields_list and not values.get("sequence") and values.get("method_id"):
            values["sequence"] = self._next_sequence(values["method_id"])
        return values

    def _next_sequence(self, method_id):
        last = self.sudo().search([("method_id", "=", method_id)], order="sequence desc", limit=1)
        return (last.sequence if last else 0) + 1

    @api.model_create_multi
    def create(self, vals_list):
        next_by_method = {}
        for vals in vals_list:
            method_id = vals.get("method_id")
            if method_id and "sequence" not in vals:
                next_seq = next_by_method.get(method_id)
                if next_seq is None:
                    next_seq = self._next_sequence(method_id)
                vals["sequence"] = next_seq
                next_by_method[method_id] = next_seq + 1
        steps = super().create(vals_list)
        steps.method_id._close_completed_setup_of_ways()
        return steps

    def write(self, vals):
        methods = self.method_id
        result = super().write(vals)
        if {"duration_minutes", "method_id"} & set(vals):
            (methods | self.method_id)._close_completed_setup_of_ways()
        return result

    @api.depends("method_id", "sequence")
    def _compute_display_name(self):
        for step in self:
            step.display_name = f"{step.method_id.code} – {step.sequence}"

    def _in_use_domain(self):
        # A step uses its location while its method is in use.
        return Domain("method_id.active", "=", True)

    @api.constrains("instruction")
    def _check_instruction(self):
        if any(not ((step.instruction or "").strip()) for step in self):
            raise ValidationError(self.env._("Say what to do in the step."))
