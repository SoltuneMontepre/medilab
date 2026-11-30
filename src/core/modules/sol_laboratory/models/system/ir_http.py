from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_HTTP, MODEL_PERSON

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_http as IrHttpBase
else:
    IrHttpBase = object


# HTTP
class IrHttp(models.AbstractModel, IrHttpBase):
    _inherit = MODEL_IR_HTTP

    def session_info(self):
        info = super().session_info()
        info["is_laboratory_person"] = bool(self.env[MODEL_PERSON]._current())
        return info
