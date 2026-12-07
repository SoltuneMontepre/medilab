from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT, MODEL_PAYMENT_REJECT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_payment_reject as PaymentRejectBase
else:
    PaymentRejectBase = object


# Từ chối khoản thanh toán
class PaymentReject(models.TransientModel, PaymentRejectBase):
    _name = MODEL_PAYMENT_REJECT
    _description = "Reject a Payment"

    if not TYPE_CHECKING:
        # The draft payment the accountant rejects.
        payment_id = fields.Many2one(MODEL_ACCOUNT_PAYMENT, required=True, ondelete="cascade")
        # Why the payment is rejected; the salesperson and the customer receive it.
        reason = fields.Text(required=True)

    def action_reject(self):
        self.ensure_one()
        self.payment_id.rejection_reason = self.reason
        self.payment_id.action_reject_payment()
        return {"type": "ir.actions.act_window_close"}
