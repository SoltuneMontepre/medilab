from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_STARTER
from odoo.addons.sol_assistant.services.bedrock_client import BedrockClient
from odoo.addons.sol_assistant.services.operations import declared_operations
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
                # Each operation's label by its name, which the panel writes in a reply in place of the name.
                "operations": {name: operation.label_in(self.env) for name, operation in declared_operations().items()},
                # The messages a new conversation offers to send.
                "starters": self.env[MODEL_ASSISTANT_STARTER]._offered(),
            }
        return info
