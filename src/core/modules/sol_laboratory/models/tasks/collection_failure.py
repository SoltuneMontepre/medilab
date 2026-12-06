from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_COLLECTION_FAILURE, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_collection_failure as CollectionFailureBase
else:
    CollectionFailureBase = object


# Không Lấy Được Mẫu
class CollectionFailure(models.TransientModel, CollectionFailureBase):
    _name = MODEL_COLLECTION_FAILURE
    _description = "Collection Failed"

    if not TYPE_CHECKING:
        # The started sample collection task on which the customer handed nothing over.
        task_id = fields.Many2one(MODEL_TASK, string="Task", required=True, ondelete="cascade")
        # Why nothing was collected, such as nobody being at the site or the samples not being ready.
        reason = fields.Text(required=True)

    def action_confirm(self):
        self.ensure_one()
        self.task_id.action_collection_failed(self.reason)
        return {"type": "ir.actions.act_window_close"}
