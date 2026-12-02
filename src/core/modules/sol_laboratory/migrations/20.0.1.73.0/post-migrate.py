from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

SELECTION = "ir.model.fields.selection"
VIEW = "ir.ui.view"

# Records whose Vietnamese changed: Download is written in sentence case.
CHANGED = [
    (SELECTION, "selection__medilab_audit_entry__action__download"),
    (VIEW, "portal_my_test_reports"),
    (VIEW, "view_medilab_archive_file_form"),
    (VIEW, "view_medilab_archive_file_list"),
    (VIEW, "view_medilab_laboratory_file_version_form"),
]


def migrate(cr, _version):
    # A role's group is named after the role in every language, not after its code.
    cr.execute("UPDATE res_groups g SET name = r.name FROM medilab_role r WHERE r.group_id = g.id")
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
