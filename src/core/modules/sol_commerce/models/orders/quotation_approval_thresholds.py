from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from odoo.addons.sol_commerce.constants.models import MODEL_QUOTATION_APPROVAL_THRESHOLDS
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER, APPROVAL_TOTAL_PARAMETER
from odoo.addons.sol_commerce.constants.xml_ids import ALL_ORDERS_GROUP
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_CONFIG_PARAMETER

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_quotation_approval_thresholds as QuotationApprovalThresholdsBase
else:
    QuotationApprovalThresholdsBase = object


# Ngưỡng Duyệt Báo Giá: the Head of Sales sets above which discount and total they approve a quotation before it is sent.
class QuotationApprovalThresholds(models.TransientModel, QuotationApprovalThresholdsBase):
    _name = MODEL_QUOTATION_APPROVAL_THRESHOLDS
    _description = "Quotation Approval Thresholds"

    if not TYPE_CHECKING:
        # The discount share, in percent, above which a quotation needs approval; 0 sets no threshold.
        discount = fields.Float(
            string="Discount above (%)",
            default=lambda self: self.env[MODEL_IR_CONFIG_PARAMETER].sudo().get_float(APPROVAL_DISCOUNT_PARAMETER),
        )
        # The company's currency, in which the total is set.
        currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
        # The total with VAT above which a quotation needs approval; 0 sets no threshold.
        total = fields.Monetary(
            string="Total above",
            default=lambda self: self.env[MODEL_IR_CONFIG_PARAMETER].sudo().get_float(APPROVAL_TOTAL_PARAMETER),
        )

    @api.constrains("discount", "total")
    def _check_thresholds(self):
        for thresholds in self:
            if not 0 <= thresholds.discount <= 100 or thresholds.total < 0:
                raise ValidationError(
                    self.env._("Give a discount between 0 and 100% and a total of at least 0; 0 sets no threshold.")
                )

    def action_save(self):
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group(ALL_ORDERS_GROUP)):
            raise AccessError(self.env._("Only the Head of Sales sets the approval thresholds."))
        params = self.env[MODEL_IR_CONFIG_PARAMETER].sudo()
        params.set_float(APPROVAL_DISCOUNT_PARAMETER, self.discount)
        params.set_float(APPROVAL_TOTAL_PARAMETER, self.total)
        return {"type": "ir.actions.act_window_close"}
