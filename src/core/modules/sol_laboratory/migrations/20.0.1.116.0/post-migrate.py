from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ACTIONS_ACT_WINDOW,
    MODEL_IR_ACTIONS_SERVER,
    MODEL_IR_UI_MENU,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_PERMISSION,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

# Shipped permissions of the result file formats and their columns, which Odoo keeps because they load without updates.
LEFTOVER_PERMISSIONS = (
    "sol_laboratory.permission_result_file_format_create_all",
    "sol_laboratory.permission_result_file_format_edit_all",
    "sol_laboratory.permission_result_file_format_archive_all",
    "sol_laboratory.permission_result_file_format_delete_all",
    "sol_laboratory.permission_result_file_column_create_all",
    "sol_laboratory.permission_result_file_column_edit_all",
    "sol_laboratory.permission_result_file_column_delete_all",
)

# Quality registrations are now registrations and designations. These records load without updates, so their new
# English name is written here.
RENAMED = {
    "sol_laboratory.permission_quality_registration_create_all": "Create registrations and designations",
    "sol_laboratory.permission_quality_registration_edit_all": "Edit registrations and designations",
    "sol_laboratory.permission_quality_registration_archive_all": "Archive registrations and designations",
    "sol_laboratory.permission_quality_registration_delete_all": "Delete registrations and designations",
    "sol_laboratory.ir_cron_quality_registration_expiry": "Registration and designation expiry",
    "sol_laboratory.scheduled_job_quality_registration_expiry": "Registration and designation expiry",
    "sol_laboratory.sequence_quality_registration": "Registration or Designation",
}

# The renamed records, whose Vietnamese is loaded again from the module's terms.
CHANGED = [
    (MODEL_PERMISSION, "permission_quality_registration_create_all"),
    (MODEL_PERMISSION, "permission_quality_registration_edit_all"),
    (MODEL_PERMISSION, "permission_quality_registration_archive_all"),
    (MODEL_PERMISSION, "permission_quality_registration_delete_all"),
    (MODEL_IR_ACTIONS_SERVER, "ir_cron_quality_registration_expiry_ir_actions_server"),
    (MODEL_SCHEDULED_JOB, "scheduled_job_quality_registration_expiry"),
    (MODEL_MAIL_MESSAGE_SUBTYPE, "event_quality_registration_expiry"),
    (MODEL_IR_ACTIONS_ACT_WINDOW, "action_medilab_quality_registration"),
    (MODEL_IR_UI_MENU, "menu_quality_registration"),
]


def migrate(cr, _version):
    # Results no longer read their value from a file. The permissions go with their groups and accesses; their external
    # ids go first, as a permission that comes with a module cannot be deleted.
    env = api.Environment(cr, SUPERUSER_ID, {})
    permissions = env[MODEL_PERMISSION]
    for xmlid in LEFTOVER_PERMISSIONS:
        permissions |= env.ref(xmlid, raise_if_not_found=False) or permissions
    env["ir.model.data"].search([("model", "=", MODEL_PERMISSION), ("res_id", "in", permissions.ids)]).unlink()
    permissions.unlink()
    env.flush_all()
    # Odoo deletes the removed models but leaves their tables and rows behind, whose foreign keys would keep the
    # parameters and units the columns name from being deleted.
    cr.execute("DROP TABLE IF EXISTS medilab_result_file_column, medilab_result_file_format CASCADE")
    for xmlid, name in RENAMED.items():
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            record.write({"name": name})
    env.flush_all()
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
