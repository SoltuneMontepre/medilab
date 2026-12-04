from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Records whose Vietnamese changed: the package page no longer offers adding a parameter.
CHANGED = [("ir.ui.view", "catalog_package_page")]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
