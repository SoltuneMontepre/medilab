from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_SIGNING_CONFIRMATION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_signing_confirmation as SigningConfirmationBase
else:
    SigningConfirmationBase = object


# Xác Nhận Ký: quotation approvals name the order and explain why approval is requested.
class SigningConfirmation(models.TransientModel, SigningConfirmationBase):
    _inherit = MODEL_SIGNING_CONFIRMATION

    if not TYPE_CHECKING:
        # Summary of the quotation awaiting a signature, empty when signing other documents.
        quotation_summary = fields.Text(compute="_compute_quotation_summary")

    @api.depends_context("lang")
    @api.depends("document_model", "document_id")
    def _compute_quotation_summary(self):
        orders = self.env[MODEL_SALE_ORDER]
        for wizard in self:
            order = orders.browse(wizard.document_id).exists() if wizard.document_model == MODEL_SALE_ORDER else orders
            wizard.quotation_summary = order._quotation_approval_summary() if order else False
