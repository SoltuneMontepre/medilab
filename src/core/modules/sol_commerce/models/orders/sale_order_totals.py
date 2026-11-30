from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderTotalsBase
else:
    SaleOrderTotalsBase = object


# Đơn Hàng: the totals shown under the order lines.
class SaleOrderTotals(models.Model, SaleOrderTotalsBase):
    _inherit = MODEL_SALE_ORDER

    @api.depends_context("lang")
    def _compute_extra_total_fields(self):
        """The discount total excludes VAT, as the line prices and the discount line do; Odoo's includes it and its
        Vietnamese leaves the label untranslated."""
        for order in self:
            excluded, _included = order._get_advantages()
            lines = [{"label": self.env._("Total Advantage"), "value": abs(excluded)}] if excluded else []
            order.extra_total_fields = [{"sequence": 1, "name": "basic", "lines": lines}]
