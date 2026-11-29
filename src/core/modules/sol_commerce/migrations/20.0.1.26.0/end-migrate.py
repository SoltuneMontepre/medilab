from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER


def migrate(cr, _version):
    # Quotations sent before the follow-up task existed still wait for the customer. It runs once the module's
    # translations are loaded, so the tasks take the task type's Vietnamese name.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env[MODEL_SALE_ORDER].search([("state", "=", "sent")])._create_follow_up_task()
