from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.xml_ids import ALL_ORDERS_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderBase
else:
    SaleOrderBase = object


# Đơn Hàng: an order the customer has paid on is cancelled only by the Head of Sales.
class SaleOrderPaidCancellation(models.Model, SaleOrderBase):
    _inherit = MODEL_SALE_ORDER

    def action_sales_cancel(self):
        self._check_paid_cancellation()
        return super().action_sales_cancel()

    def action_customer_cancel(self):
        self._check_paid_cancellation()
        return super().action_customer_cancel()

    def _check_paid_cancellation(self):
        """Refuse anyone but the Head of Sales an order that has received a verified payment."""
        if self.env.su or self.env.user.has_group(ALL_ORDERS_GROUP):
            return
        for order in self:
            if order._verified_order_amount():
                raise UserError(
                    self.env._("%s is paid. Only the Head of Sales can cancel a paid order.", order.display_name)
                )
