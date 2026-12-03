from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_ARRIVAL, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_arrival as SampleArrivalBase
else:
    SampleArrivalBase = object


# Mẫu Đã Về Đến Đơn Vị
class SampleArrival(models.TransientModel, SampleArrivalBase):
    _name = MODEL_SAMPLE_ARRIVAL
    _description = "Samples Arrived"

    if not TYPE_CHECKING:
        # The sample collection task whose samples arrived at the laboratory.
        task_id = fields.Many2one(MODEL_TASK, string="Task", required=True, ondelete="cascade")
        # Where the samples are stored in the central store, such as "Fridge 2, shelf B"; empty when not named.
        storage_location = fields.Char(string="Storage Location")

    def action_confirm(self):
        self.ensure_one()
        self.task_id.action_confirm_arrival(self.storage_location or None)
        return {"type": "ir.actions.act_window_close"}
