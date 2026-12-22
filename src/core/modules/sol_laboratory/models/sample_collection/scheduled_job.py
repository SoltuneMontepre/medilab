from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SCHEDULED_JOB

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object

SAMPLE_RETENTION_JOB = "sample.retention.reminders"


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _queue_sample_retention_reminders(self):
        samples = self.env[MODEL_SAMPLE].sudo()
        # The item key is the sample, so a sample is queued once however often the job runs.
        for sample in samples.search(samples._disposal_due_domain()):
            self.queue(SAMPLE_RETENTION_JOB, f"sample:{sample.id}", document=sample)

    def _handle_sample_retention_reminders(self, item):
        sample = item._document()
        if sample and sample.exists():
            sample._open_disposal_tasks()
