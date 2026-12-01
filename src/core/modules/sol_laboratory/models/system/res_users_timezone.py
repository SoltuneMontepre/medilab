from typing import TYPE_CHECKING

from odoo import api, models
from odoo.tools import frozendict

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_COMPANY, MODEL_RES_PARTNER, MODEL_RES_USERS

if TYPE_CHECKING:
    from medilab_model_types import Model_res_users as ResUsersBase
else:
    ResUsersBase = object


# Tài Khoản: a user reads the times the server renders in their own time zone, or else in the company's.
class ResUsersTimezone(models.Model, ResUsersBase):
    _inherit = MODEL_RES_USERS

    @api.model_create_multi
    def create(self, vals_list):
        # A new user starts in the company's time zone unless they or their contact have one.
        companies = self.env[MODEL_RES_COMPANY].sudo()
        partners = self.env[MODEL_RES_PARTNER].sudo()
        for vals in vals_list:
            if vals.get("tz") or partners.browse(vals.get("partner_id")).tz:
                continue
            company = companies.browse(vals["company_id"]) if vals.get("company_id") else self.env.company
            if company.tz:
                vals["tz"] = company.tz
        return super().create(vals_list)

    @api.model
    def context_get(self):
        context = super().context_get()
        if context.get("tz"):
            return context
        zone = self.env.user.company_id.tz
        return frozendict(context, tz=zone) if zone else context
