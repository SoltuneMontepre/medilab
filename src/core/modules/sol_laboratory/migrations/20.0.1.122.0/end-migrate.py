from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST


def migrate(cr, _version):
    # A change request waiting for its chain is now a task of the role whose level signs it next. Each request raised
    # before gets its task without a notice, once the translations are loaded, so the task takes the type's Vietnamese
    # name.
    env = api.Environment(cr, SUPERUSER_ID, {"install_mode": True})
    env[MODEL_CHANGE_REQUEST].search([("status", "=", STATE_REQUESTED)])._open_approval_task()
