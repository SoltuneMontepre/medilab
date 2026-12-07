from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_COLLECTION_START, MODEL_SAMPLE, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_collection_start as CollectionStartBase
else:
    CollectionStartBase = object


# Bắt Đầu Thu Mẫu
class CollectionStart(models.TransientModel, CollectionStartBase):
    _name = MODEL_COLLECTION_START
    _description = "Start Collection"

    if not TYPE_CHECKING:
        # The assigned collection task to start.
        task_id = fields.Many2one(MODEL_TASK, string="Task", required=True, readonly=True, ondelete="cascade")
        # Every sample that will appear in the trip's handover record.
        sample_ids = fields.Many2many(MODEL_SAMPLE, string="Samples", compute="_compute_sample_ids")

    @api.depends("task_id")
    def _compute_sample_ids(self):
        for wizard in self:
            wizard.sample_ids = wizard.task_id._samples_to_collect() if wizard.task_id else self.env[MODEL_SAMPLE]

    def action_confirm(self):
        self.ensure_one()
        self.task_id.action_start()
        return {"type": "ir.actions.act_window_close"}
