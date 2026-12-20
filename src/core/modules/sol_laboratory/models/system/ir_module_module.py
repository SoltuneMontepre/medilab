from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_MODULE_MODULE, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_module_module as IrModuleModuleBase
else:
    IrModuleModuleBase = object


# Module
class IrModuleModule(models.Model, IrModuleModuleBase):
    _inherit = MODEL_IR_MODULE_MODULE

    def _update_translations(self, filter_lang=None, overwrite=False):
        # Loading terms translates records in the database, without a write: names stored from them are written again.
        result = super()._update_translations(filter_lang=filter_lang, overwrite=overwrite)
        self.env[MODEL_TASK]._name_queues_after_translations(self.mapped("name"))
        return result
