from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.portal import SETTINGS_PAGE
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    ("ir.ui.view", "catalog_page"),
    ("ir.ui.view", "customer_account"),
    ("ir.ui.view", "portal_my_details_customer"),
    ("ir.ui.view", "account_navigation"),
    ("ir.ui.view", "account_language_settings"),
    ("ir.ui.view", "account_profile_fields"),
    ("ir.ui.view", "account_profile_footer"),
    ("ir.ui.view", "portal_notification_preferences_form"),
]
NOTIFICATION_ENTRY = "sol_commerce.portal_entry_notifications"


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
    env = api.Environment(cr, SUPERUSER_ID, {})
    entry = env.ref(NOTIFICATION_ENTRY, raise_if_not_found=False)
    if entry:
        entry.write({"url": f"{SETTINGS_PAGE}#notification-preferences"})
