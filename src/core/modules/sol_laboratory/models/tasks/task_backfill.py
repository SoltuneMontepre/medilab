from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_LABORATORY_FOLDER,
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskBackfillBase
else:
    TaskBackfillBase = object


# Nhiệm Vụ: documents already waiting for someone when their waiting step became a task get that task, and tasks whose
# step is gone are cancelled, for an upgrade or a demo loaded from data.
class TaskBackfill(models.Model, TaskBackfillBase):
    _inherit = MODEL_TASK

    @api.model
    def _open_missing_waiting_tasks(self):
        """Open the task of every waiting step that has none and cancel the stuck ones, telling nobody. Running it again
        changes nothing."""
        env = self.sudo().with_context(install_mode=True).env
        env[MODEL_CHANGE_REQUEST].search([("status", "=", STATE_REQUESTED)])._open_approval_task()
        results = env[MODEL_TEST_RESULT]
        results._open_missing_approval_tasks()
        results._open_missing_assessment_tasks()
        env[MODEL_TEST_REPORT]._open_pending_signing_tasks()
        env[MODEL_LABORATORY_FOLDER]._open_missing_retention_review_tasks()
        bookings = env[MODEL_MACHINE_BOOKING]
        bookings._open_missing_move_tasks()
        bookings._open_missing_review_tasks()
        samples = env[MODEL_SAMPLE]
        samples._open_missing_recollection_tasks()
        samples.search(samples._disposal_due_domain())._open_disposal_tasks()
        env[MODEL_SAMPLE_HANDOVER]._cancel_stuck_receipt_tasks()
        env[MODEL_PARAMETER_METHOD]._cancel_archived_setup()
