from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_demo.demo_handover_signatures import SIGNING_PHONE, seed_handover_signatures
from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_SAMPLE_RETURN
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_return as SampleReturnBase
else:
    SampleReturnBase = object

# The handover records the customer signed on the sample delivery staff's phone, by the end of their xml id, with how
# long ago they signed. The records of a trip not yet arrived are signed now, after its collection task was created, so
# the task opens them.
SIGNED_AGO = {
    "fewer": timedelta(hours=3),
    "excess": timedelta(days=40),
    "collected": timedelta(hours=21),
    "label_scan": timedelta(hours=2),
    "portions": timedelta(hours=1),
    "corrected": timedelta(),
    "correction": timedelta(),
}


# Trả Mẫu
class SampleReturn(models.Model, SampleReturnBase):
    _inherit = MODEL_SAMPLE_RETURN

    @api.model
    def _seed_signatures_demo(self):
        """Sign the handover records of fewer and of excess samples with their signature, as returning extras needs a
        signed record, and those of the samples split into portions, as printing a label does, and complete every
        signed record with the staff member's signature and its PDF. An upgrade skips a data file's change to a record
        it created, so signing runs here. Safe to run again."""
        now = fields.Datetime.now()
        device = self.env.ref(SIGNING_PHONE)
        for name, ago in SIGNED_AGO.items():
            record = reference_as(self.env[MODEL_HANDOVER_RECORD], f"sol_demo.demo_handover_record_{name}")
            if record.status != "draft":
                continue
            signature = self.env.ref(f"sol_demo.demo_ir_attachment_handover_{name}_signature")
            record.sudo().write(
                {
                    "status": "signed",
                    "signed_at": now - ago,
                    "signed_device_id": device.id,
                    "signature_attachment_id": signature.id,
                }
            )
        seed_handover_signatures(self.env)
