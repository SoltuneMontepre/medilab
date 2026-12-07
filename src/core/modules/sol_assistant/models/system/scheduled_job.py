from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_CONVERSATION
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS, MODEL_SCHEDULED_JOB

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object

# Kind of the cleanup item that removes old conversations.
CONVERSATIONS_KIND = "assistant_conversations"


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _queue_cleanup(self):
        super()._queue_cleanup()
        self.queue(self.key, f"{CONVERSATIONS_KIND}:{fields.Date.today()}", payload={"kind": CONVERSATIONS_KIND})

    def _handle_cleanup(self, item):
        if item.payload["kind"] != CONVERSATIONS_KIND:
            return super()._handle_cleanup(item)
        days = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_retention_days")
        conversations = self.env[MODEL_ASSISTANT_CONVERSATION].sudo()
        cutoff = fields.Datetime.now() - timedelta(days=days)
        conversations.search(conversations._cleanup_domain(cutoff)).unlink()
        return None
