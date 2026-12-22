from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION
from odoo.addons.sol_commerce.constants.orders import QUOTATION_EXPIRED, QUOTATION_SENT
from odoo.addons.sol_commerce.constants.tasks import FOLLOW_UP_ACTION
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_quotation as QuotationBase
else:
    QuotationBase = object


# Báo Giá: the customer's answer ends the salesperson's follow-up of its order, which stays open and overdue once the
# quotation runs out; an accepted quotation leaves the order to confirm and a declined one the quotation to revise.
class Quotation(models.Model, QuotationBase):
    _inherit = MODEL_QUOTATION

    def write(self, vals):
        result = super().write(vals)
        if "status" in vals:
            orders = self.order_id.sudo()
            if vals["status"] == QUOTATION_SENT:
                orders._create_follow_up_task()
            elif vals["status"] != QUOTATION_EXPIRED:
                self.env[MODEL_TASK]._close_for_document(orders, FOLLOW_UP_ACTION)
                orders._create_answer_task(vals["status"])
        return result
