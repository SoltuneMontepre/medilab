from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import MODEL_CUSTOMER_SALES_TERMS
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_RES_PARTNER

if TYPE_CHECKING:
    from medilab_model_types import Model_res_partner as ResPartnerBase
else:
    ResPartnerBase = object


# Đối Tác: opens the laboratory customer's sales terms (including Allow Credit) from the partner form.
class ResPartner(models.Model, ResPartnerBase):
    _inherit = MODEL_RES_PARTNER

    def action_open_sales_terms(self):
        """Open Customer Sales Terms filtered to this partner's laboratory customer."""
        self.ensure_one()
        self.check_access("read")
        customer = self.env[MODEL_CUSTOMER].sudo().search([("partner_id", "=", self.id)], limit=1)
        if not customer:
            raise UserError(self.env._("%s is not a laboratory customer yet.", self.display_name))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Sales Terms"),
            "res_model": MODEL_CUSTOMER_SALES_TERMS,
            "view_mode": "list",
            "domain": [("customer_id", "=", customer.id)],
            "context": {"search_default_customer_id": customer.id, "default_customer_id": customer.id},
        }
