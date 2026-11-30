from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_DECLINE, MODEL_SALE_ORDER

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_quotation_decline as QuotationDeclineBase
else:
    QuotationDeclineBase = object


# Từ Chối Duyệt Báo Giá
class QuotationDecline(models.TransientModel, QuotationDeclineBase):
    _name = MODEL_QUOTATION_DECLINE
    _description = "Decline a Quotation Approval"

    if not TYPE_CHECKING:
        # The order whose quotation approval is declined.
        order_id = fields.Many2one(MODEL_SALE_ORDER, required=True, ondelete="cascade")
        # Why the approval is declined; the salesperson receives it.
        reason = fields.Text(required=True)

    def action_decline(self):
        self.ensure_one()
        self.order_id.action_reject(self.reason)
        return {"type": "ir.actions.act_window_close"}
