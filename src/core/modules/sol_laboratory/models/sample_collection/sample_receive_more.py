from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_PACKAGING_TYPE, MODEL_SAMPLE, MODEL_SAMPLE_RECEIVE_MORE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_receive_more as SampleReceiveMoreBase
else:
    SampleReceiveMoreBase = object


# Nhận Thêm Mẫu
class SampleReceiveMore(models.TransientModel, SampleReceiveMoreBase):
    _name = MODEL_SAMPLE_RECEIVE_MORE
    _description = "Receive More"

    if not TYPE_CHECKING:
        # The held sample whose receipt will be completed.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, readonly=True, ondelete="cascade")
        # The total number of physical samples now received, including those received before.
        received_count = fields.Integer(string="Total Amount Received", required=True)
        # The packaging that holds the samples.
        packaging_type_id = fields.Many2one(MODEL_PACKAGING_TYPE, string="Packaging", required=True)
        # Where the received samples are stored.
        storage_location = fields.Char()
        # Staff attest that the material now received is sufficient for testing.
        sufficient = fields.Boolean(string="The sample is now sufficient for testing")

    def action_confirm(self):
        self.ensure_one()
        if not self.sufficient:
            raise UserError(self.env._("Confirm that the sample is now sufficient for testing."))
        self.sample_id.action_receive_more(self.received_count, self.packaging_type_id, self.storage_location)
        return {"type": "ir.actions.act_window_close"}
