from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine as MachineBase
else:
    MachineBase = object


# Máy: the raw data a result measured on the machine is sent with.
class MachineResultFile(models.Model, MachineBase):
    _inherit = MODEL_MACHINE

    if not TYPE_CHECKING:
        # True when a result measured on the machine is sent only once a file of its sample's folders is linked to it.
        raw_data_required = fields.Boolean(string="Requires Raw Data")
