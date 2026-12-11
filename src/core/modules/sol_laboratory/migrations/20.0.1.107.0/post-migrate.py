from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

MINUTES_PARAMETER = "sol_laboratory.signing_confirmation_minutes"
# Records whose Vietnamese changed: My Signature says how often signing asks for a code.
CHANGED = [("ir.ui.view", "view_medilab_my_signature_form")]


def migrate(cr, _version):
    # The signing confirmation is set in hours; minutes kept in the parameter are not carried over.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["ir.config_parameter"].search([("key", "=", MINUTES_PARAMETER)]).unlink()
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
