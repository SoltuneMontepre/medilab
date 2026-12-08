from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_ARRIVAL,
    MODEL_TASK,
)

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

        # Signed handover lines with the sample details that this confirmation will record.
        receiving_line_ids = fields.Many2many(
            MODEL_HANDOVER_RECORD_SAMPLE, compute="_compute_sample_outcomes", string="To Receive"
        )
        # The trip's uncollected samples that will wait for another collection.
        uncollected_sample_ids = fields.Many2many(
            MODEL_SAMPLE, compute="_compute_sample_outcomes", string="Still Expected"
        )

    @api.depends("task_id")
    def _compute_sample_outcomes(self):
        for arrival in self:
            task = arrival.task_id
            lines = task._signed_lines() if task else self.env[MODEL_HANDOVER_RECORD_SAMPLE]
            collecting = (
                task._collection_samples().filtered(lambda sample: sample.status == "collecting")
                if task
                else self.env[MODEL_SAMPLE]
            )
            arrival.receiving_line_ids = lines
            arrival.uncollected_sample_ids = collecting - lines.sample_id

    def action_confirm(self):
        self.ensure_one()
        self.task_id.action_confirm_arrival(self.storage_location or None)
        return {"type": "ir.actions.act_window_close"}
