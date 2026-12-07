from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW
from odoo.addons.sol_laboratory.constants.portal import SETTINGS_PAGE
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    (MODEL_IR_UI_VIEW, "catalog_page"),
    (MODEL_IR_UI_VIEW, "customer_account"),
    (MODEL_IR_UI_VIEW, "portal_my_details_customer"),
    (MODEL_IR_UI_VIEW, "account_navigation"),
    (MODEL_IR_UI_VIEW, "account_language_settings"),
    (MODEL_IR_UI_VIEW, "account_profile_fields"),
    (MODEL_IR_UI_VIEW, "account_profile_footer"),
    (MODEL_IR_UI_VIEW, "portal_notification_preferences_form"),
]
NOTIFICATION_ENTRY = "sol_commerce.portal_entry_notifications"


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
    env = api.Environment(cr, SUPERUSER_ID, {})
    entry = env.ref(NOTIFICATION_ENTRY, raise_if_not_found=False)
    if entry:
        entry.write({"url": f"{SETTINGS_PAGE}#notification-preferences"})
