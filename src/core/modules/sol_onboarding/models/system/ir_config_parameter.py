from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.audit import MASK_SECRET
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_CONFIG_PARAMETER
from odoo.addons.sol_onboarding.constants.onboarding import AI_KEY_PARAMETER

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_config_parameter as IrConfigParameterBase
else:
    IrConfigParameterBase = object


# Tham Số Hệ Thống: Laboratory audits them, and the key of the AI is a secret the trail must not hold.
class IrConfigParameter(models.Model, IrConfigParameterBase):
    _inherit = MODEL_IR_CONFIG_PARAMETER

    def _audit_mask(self, field_name):
        if field_name == "value" and self.sudo().key == AI_KEY_PARAMETER:
            return MASK_SECRET
        return super()._audit_mask(field_name)
