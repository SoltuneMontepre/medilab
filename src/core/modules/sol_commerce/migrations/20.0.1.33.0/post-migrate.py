from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Records whose Vietnamese changed: an order's result reads Issued once its report is issued and Sent only once the
# report is sent to the customer, and the date a report on the portal home was issued reads Issued on.
CHANGED = [
    ("ir.model.fields.selection", "selection__sale_order__result_status__reported"),
    ("ir.ui.view", "portal_home_action"),
]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
