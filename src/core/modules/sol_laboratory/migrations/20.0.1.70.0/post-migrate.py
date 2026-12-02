from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS


def migrate(cr, _version):
    # Users without a time zone read server-rendered times in UTC; they start in their company's, as new users do.
    env = api.Environment(cr, SUPERUSER_ID, {})
    users = env[MODEL_RES_USERS].with_context(active_test=False).search([("tz", "=", False)])
    for company, members in users.grouped("company_id").items():
        if company.tz:
            members.write({"tz": company.tz})
