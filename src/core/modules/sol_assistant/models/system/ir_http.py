from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_assistant.services.bedrock_client import BedrockClient
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_HTTP

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_http as IrHttpBase
else:
    IrHttpBase = object


# HTTP
class IrHttp(models.AbstractModel, IrHttpBase):
    _inherit = MODEL_IR_HTTP

    def session_info(self):
        info = super().session_info()
        if self.env.user._is_internal():
            info["assistant"] = {
                "available": BedrockClient.configured(),
                "administrator": self.env.user.has_group("sol_laboratory.group_role_administrator"),
            }
        return info
