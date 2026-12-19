from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_PERMISSION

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
