from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [
    ("ir.ui.view", "portal_notifications"),
    ("ir.ui.view", "notification_bell"),
    ("ir.ui.view", "notification_summary"),
    ("ir.ui.view", "portal_settings"),
    ("ir.ui.view", "portal_subcontractor_preferences"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
