from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleHandoverProgressBase
else:
    SampleHandoverProgressBase = object


# Mẫu: receiving a sample gives the person who received it the task of handing its request's samples over to their
# departments; the task ends once none is left to hand over, as when the last is handed over or the sample is cancelled.
class SampleHandoverProgress(models.Model, SampleHandoverProgressBase):
    _name = MODEL_SAMPLE
    _inherit = MODEL_SAMPLE

    def write(self, vals):
        result = super().write(vals)
        if "status" in vals:
            self.request_id._close_department_handover()
        return result

    def _record_receipt(self):
        result = super()._record_receipt()
        self.request_id._queue_department_handover(self._current_person())
        return result
