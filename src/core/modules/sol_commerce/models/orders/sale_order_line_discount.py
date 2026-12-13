from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER_DISCOUNT, MODEL_SALE_ORDER_LINE

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order_line as SaleOrderLineDiscountBase
else:
    SaleOrderLineDiscountBase = object


def _computation_key(line):
    """The tax computation key of a discount line, which tells the lines of one discount apart by tax."""
    data = line.extra_tax_data
    return data.get("computation_key") if isinstance(data, dict) else None


# Dòng Đơn Hàng: a discount line on the whole quotation keeps its percentage, so it follows the order's prices.
class SaleOrderLineDiscount(models.Model, SaleOrderLineDiscountBase):
    _inherit = MODEL_SALE_ORDER_LINE

    if not TYPE_CHECKING:
        # The percentage a discount line on the whole quotation takes off the ordered lines; 0 on any other line.
        quotation_discount_percent = fields.Float()

    def _recalculate_from_percentage(self):
        """Replace the whole-quotation discount lines among these by lines calculated from their percentage on the
        prices their order has now. The prices are the system's, so the discount follows them whoever changed them."""
        lines = self.sudo().filtered("quotation_discount_percent").sorted("id")
        for order, order_lines in lines.grouped("order_id").items():
            # One discount makes a line for each tax of the order, all with its percentage.
            discounts = order_lines.grouped(_computation_key)
            percentages = [discount[:1].quotation_discount_percent for discount in discounts.values()]
            order_lines.unlink()
            for percentage in percentages:
                self.env[MODEL_SALE_ORDER_DISCOUNT].sudo().create(
                    {"sale_order_id": order.id, "discount_type": "so_discount", "discount_percentage": percentage / 100}
                )._create_discount_lines()
