from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    (MODEL_IR_UI_VIEW, "portal_notifications"),
    (MODEL_IR_UI_VIEW, "notification_bell"),
    (MODEL_IR_UI_VIEW, "notification_summary"),
    (MODEL_IR_UI_VIEW, "portal_settings"),
    (MODEL_IR_UI_VIEW, "portal_subcontractor_preferences"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
