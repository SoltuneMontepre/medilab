from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.jobs import DISPATCHES_OVERDUE_JOB
from odoo.addons.sol_laboratory.constants.models import MODEL_SCHEDULED_JOB, MODEL_SUBCONTRACT_DISPATCH

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _queue_subcontract_dispatches_overdue(self):
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH]
        # The item key is the dispatch, so a dispatch is queued once however often the job runs; one whose results all
        # came back is not queued, so it is told if a rejected result reopens it.
        overdue = (
            dispatches.sudo().search(dispatches._overdue_domain()).filtered(lambda dispatch: dispatch._is_overdue())
        )
        for dispatch in overdue:
            self.queue(DISPATCHES_OVERDUE_JOB, f"subcontract_dispatch:{dispatch.id}:overdue", document=dispatch)

    def _handle_subcontract_dispatches_overdue(self, item):
        dispatch = item._document()
        if dispatch and dispatch.exists():
            dispatch._notify_overdue()
