from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MEASUREMENT_UNIT
from odoo.addons.sol_laboratory.fields.nullable_float import NullableFloat
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_LIMIT, MODEL_ONBOARDING_STAGED_RECORD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_limit as OnboardingStagedLimitBase
else:
    OnboardingStagedLimitBase = object

# Values a rebuild sets, which the administrator's change marks the row edited for.
LIMIT_VALUES = ("unit_text", "unit_id", "lod", "loq")


# Links a staged scope line to the unit, LOD and LOQ of one of its parameters.
class OnboardingStagedLimit(models.Model, OnboardingStagedLimitBase):
    _name = MODEL_ONBOARDING_STAGED_LIMIT
    _description = "Onboarding Staged Limit"
    _order = "id"

    if not TYPE_CHECKING:
        # Staged scope line the row is a value of.
        line_id = fields.Many2one(MODEL_ONBOARDING_STAGED_RECORD, required=True, ondelete="cascade", index=True)
        # English name of the parameter the row is for, staged or picked.
        parameter_name = fields.Char(string="Parameter", required=True)
        # Unit as the list gives it.
        unit_text = fields.Char(string="Unit Text")
        # Laboratory unit, matched or picked.
        unit_id = fields.Many2one(MODEL_MEASUREMENT_UNIT, string="Unit", domain=[("active", "=", True)])
        # Limit of detection.
        lod = NullableFloat(string="LOD", min_display_digits=1)
        # Limit of quantitation.
        loq = NullableFloat(string="LOQ", min_display_digits=1)
        # True once the administrator changes the row, so a rebuild keeps it.
        edited = fields.Boolean(string="Edited")

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("onboarding_rebuild"):
            vals_list = [{"edited": True, **vals} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("onboarding_rebuild") and set(LIMIT_VALUES) & set(vals):
            vals = {**vals, "edited": True}
        return super().write(vals)
