from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_FOLDER, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import FOLDER_RETENTION_TRIGGER, RETENTION_REVIEW_ACTION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_laboratory_folder as LaboratoryFolderRetentionTaskBase
else:
    LaboratoryFolderRetentionTaskBase = object


# Thư Mục Phòng Thí Nghiệm: an archived folder flagged after its retention date waits for the administrators as a
# review task, done once one of them approves the removal of its content.
class LaboratoryFolderRetentionTask(models.Model, LaboratoryFolderRetentionTaskBase):
    _name = MODEL_LABORATORY_FOLDER
    _inherit = MODEL_LABORATORY_FOLDER

    def action_approve_retention_removal(self):
        result = super().action_approve_retention_removal()
        self.env[MODEL_TASK]._close_for_document(self, RETENTION_REVIEW_ACTION)
        return result

    def _open_retention_review_tasks(self):
        """Give each of the folders that waits for its retention review a review task, unless it has one open."""
        tasks = self.env[MODEL_TASK]
        waiting = self.sudo().filtered(
            lambda folder: folder.retention_review_required and not folder.retention_approved_at
        )
        for folder in waiting:
            if not tasks._system_tasks_of(folder, RETENTION_REVIEW_ACTION):
                tasks._create_for_event(FOLDER_RETENTION_TRIGGER, document=folder)

    @api.model
    def _open_missing_retention_review_tasks(self):
        """Give every folder that waits for its retention review a review task, unless it has one open."""
        self.sudo().search(
            [("retention_review_required", "=", True), ("retention_approved_at", "=", False)]
        )._open_retention_review_tasks()
