from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [("ir.model.fields.selection", "selection__medilab_role__assistant_profile__lab-head")]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_assistant", CHANGED)
