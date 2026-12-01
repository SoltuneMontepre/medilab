from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

FIELD = "ir.model.fields"
SELECTION = "ir.model.fields.selection"
VIEW = "ir.ui.view"

# Records whose Vietnamese changed: samples are disposed of as "tiêu hủy", and Download is written in sentence case.
CHANGED = [
    (FIELD, "field_medilab_sample__disposal_note"),
    (FIELD, "field_medilab_sample__disposed_at"),
    (FIELD, "field_medilab_sample__disposed_by_id"),
    (FIELD, "field_medilab_sample_type__disposal_method"),
    (FIELD, "field_res_config_settings__sample_retention_reminder_days"),
    (SELECTION, "selection__medilab_audit_entry__action__download"),
    (SELECTION, "selection__medilab_sample__status__disposed"),
    (VIEW, "portal_my_test_reports"),
    (VIEW, "view_medilab_archive_file_form"),
    (VIEW, "view_medilab_archive_file_list"),
    (VIEW, "view_medilab_laboratory_file_version_form"),
    (VIEW, "view_medilab_sample_form"),
]


def migrate(cr, _version):
    # A role's group is named after the role in every language, not after its code.
    cr.execute("UPDATE res_groups g SET name = r.name FROM medilab_role r WHERE r.group_id = g.id")
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
