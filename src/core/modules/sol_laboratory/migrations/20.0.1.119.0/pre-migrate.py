from odoo import api
from odoo.api import SUPERUSER_ID

# The signing settings name the minutes field this version no longer has, and Odoo checks the settings form with every
# view added to it before it loads this one again; the view is made again from its file.
SIGNING_SETTINGS_VIEW = "sol_laboratory.res_config_settings_view_form_signing"


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    view = env.ref(SIGNING_SETTINGS_VIEW, raise_if_not_found=False)
    if view:
        view.with_context(force_delete=True).unlink()
