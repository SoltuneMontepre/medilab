from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Records whose Vietnamese changed: a line outside the accreditation scope says its tests wait for the Lab Head's unlock.
CHANGED = [("ir.model.fields.selection", "selection__sale_order_line__accreditation__not_accredited")]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_commerce", CHANGED)
