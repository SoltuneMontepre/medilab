from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleBase
else:
    SampleBase = object


# Mẫu: hold sample intake while its sales order still owes the payment required before collection.
class Sample(models.Model, SampleBase):
    _inherit = MODEL_SAMPLE

    def _receipt_refusal(self):
        refusal = super()._receipt_refusal()
        if refusal:
            return refusal
        order = self.sudo().request_id._sale_order()
        return (order and order._collection_hold()) or False
