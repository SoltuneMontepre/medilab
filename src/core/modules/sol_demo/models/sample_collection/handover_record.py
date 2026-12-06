from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record as HandoverRecordBase
else:
    HandoverRecordBase = object


# Biên Bản Giao Nhận Mẫu
class HandoverRecord(models.Model, HandoverRecordBase):
    _inherit = MODEL_HANDOVER_RECORD

    @api.model
    def _seed_trip_record_demo(self):
        """List every collecting sample of the trip in progress on its draft record, as starting the trip does, so the
        1.5 L bottle waits there to be recorded at the site. An upgrade skips a data file's change to a record it
        created, so listing runs here. Safe to run again."""
        record = reference_as(self, "sol_demo.demo_handover_record_collecting", raise_if_not_found=False)
        if record and record.status == "draft":
            collecting = record.request_id.sample_ids.filtered(lambda sample: sample.status == "collecting")
            record.sudo()._list_samples(collecting)
