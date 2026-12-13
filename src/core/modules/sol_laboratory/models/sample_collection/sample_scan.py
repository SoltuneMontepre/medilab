from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_HANDOVER, MODEL_SAMPLE_SCAN
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_scan as SampleScanBase
else:
    SampleScanBase = object


# Quét Tem Mẫu
class SampleScan(models.TransientModel, SampleScanBase):
    _name = MODEL_SAMPLE_SCAN
    _description = "Scan Sample"

    if not TYPE_CHECKING:
        # Lab code read from the sample's label.
        code = fields.Char(string="Lab Code", required=True)

    def action_confirm(self):
        self.ensure_one()
        handover = self.env[MODEL_SAMPLE_HANDOVER]._by_label((self.code or "").strip())
        if handover.received_at:
            # A label scanned again keeps the first receipt and says when it was.
            kind = "warning"
            message = self.env._(
                "%(department)s already received %(sample)s on %(date)s (%(person)s).",
                department=handover.department_id.display_name,
                sample=handover.sample_id.code,
                date=notice_datetime(self.env, handover.received_at),
                person=handover.sudo().received_by_id.name,
            )
        else:
            handover._record_department_receipt()
            kind = "success"
            message = self.env._(
                "%(department)s received %(sample)s.",
                department=handover.department_id.display_name,
                sample=handover.sample_id.code,
            )
        # Confirm the receipt and open the scan again for the next label.
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "type": kind,
                "message": message,
                "next": self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_sample_scan"),
            },
        }
