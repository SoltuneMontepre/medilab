from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_assistant.constants.limits import REQUEST_REQUESTED
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_LIMIT_REQUEST


def migrate(cr, _version):
    # Requests for more that still wait for an administrator get their task, without a notice, once the translations
    # are loaded, so each task takes its type's Vietnamese name.
    env = api.Environment(cr, SUPERUSER_ID, {"install_mode": True})
    requests = env[MODEL_ASSISTANT_LIMIT_REQUEST]
    requests.search([("state", "=", REQUEST_REQUESTED)])._create_task()
