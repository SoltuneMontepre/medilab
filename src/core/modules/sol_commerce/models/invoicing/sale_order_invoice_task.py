from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.tasks import FINAL_INVOICE_ACTION, FINAL_INVOICE_TRIGGER
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderBase
else:
    SaleOrderBase = object


# Đơn Hàng: an order on credit whose testing is completed waits in the accountants' queue as a task to draft its final
# invoice, done once the invoice is drafted, cancelled when testing resumes or the order is cancelled.
class SaleOrderInvoiceTask(models.Model, SaleOrderBase):
    _inherit = MODEL_SALE_ORDER

    def _create_final_invoice_task(self):
        """Put each confirmed order on credit whose testing is completed and whose final invoice is not drafted in the
        accountants' queue, once."""
        tasks = self.env[MODEL_TASK]
        for order in self.sudo().filtered(lambda item: item.state == "sale" and item._credit_invoice_eligible()):
            drafted = order.invoice_ids.filtered(lambda move: move.invoice_kind == "final" and move.state != "cancel")
            if not drafted and not tasks._system_tasks_of(order, FINAL_INVOICE_ACTION):
                tasks._create_for_event(FINAL_INVOICE_TRIGGER, order)

    def _cancel_final_invoice_task(self):
        self.env[MODEL_TASK]._cancel_for_document(self, FINAL_INVOICE_ACTION)
