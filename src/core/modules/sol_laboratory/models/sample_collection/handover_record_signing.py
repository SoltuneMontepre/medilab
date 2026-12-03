from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_HANDOVER_RECORD_SIGNING

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record_signing as HandoverRecordSigningBase
else:
    HandoverRecordSigningBase = object


# Chữ Ký Khách Hàng: the web screen where the customer reads the draft handover record as its PDF and signs it by hand.
class HandoverRecordSigning(models.TransientModel, HandoverRecordSigningBase):
    _name = MODEL_HANDOVER_RECORD_SIGNING
    _description = "Customer's Signature"

    if not TYPE_CHECKING:
        # The draft handover record the customer signs.
        record_id = fields.Many2one(MODEL_HANDOVER_RECORD, string="Handover Record", required=True, ondelete="cascade")
        # Fingerprint of the record as it was shown; signing is refused when the record changed since.
        preview_token = fields.Char(required=True, readonly=True)
        # True once the customer has scrolled to the end of the record's PDF.
        read_to_end = fields.Boolean()
        # The customer's handwritten signature, drawn on the screen.
        signature = fields.Binary(attachment=False)

    def action_confirm(self):
        self.ensure_one()
        if not self.read_to_end:
            raise UserError(self.env._("Have the customer read the handover record to its end before signing."))
        if not self.signature:
            raise UserError(self.env._("Have the customer sign in the box."))
        self.record_id.action_sign(bytes(self.signature), self.preview_token)
        return {"type": "ir.actions.act_window_close"}
