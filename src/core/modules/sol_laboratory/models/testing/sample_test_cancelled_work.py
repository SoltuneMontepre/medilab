from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import ASSESS_INTERRUPTION_ACTION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestCancelledWorkBase
else:
    SampleTestCancelledWorkBase = object


# Chỉ Tiêu Của Mẫu: cancelling tests, on their own or with their sample or test request, ends the work that waited on
# them elsewhere.
class SampleTestCancelledWork(models.Model, SampleTestCancelledWorkBase):
    _inherit = MODEL_SAMPLE_TEST

    def _cancel(self):
        """Also cancel the assessment of the cancelled tests' interrupted results, a draft dispatch they leave empty, a
        department's receipt of a sample none of whose tests it still does, and the request to collect again a sample
        that no longer needs it."""
        drafts = self._active_dispatches().filtered(lambda dispatch: dispatch.status == "draft")
        super()._cancel()
        tests = self.sudo()
        cancelled = tests.filtered(lambda test: test.status == "cancelled")
        self.env[MODEL_TASK]._cancel_for_document(cancelled.result_ids, ASSESS_INTERRUPTION_ACTION)
        drafts.filtered(lambda dispatch: not dispatch.sample_test_ids).write({"status": "cancelled"})
        tests.sample_id.handover_ids._cancel_unneeded_receipts()
        tests.sample_id._cancel_unneeded_recollection_tasks()
