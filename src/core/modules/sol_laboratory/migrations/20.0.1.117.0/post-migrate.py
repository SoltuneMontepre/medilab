from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ACTIONS_ACT_WINDOW,
    MODEL_IR_CONFIG_PARAMETER,
    MODEL_IR_UI_MENU,
    MODEL_PERMISSION,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.constants.settings import CERTIFICATE_WARNING_PARAMETER
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

OLD_WARNING_PARAMETER = "sol_laboratory.quality_registration_warning_days"
# Each permission on registrations and designations, and the permission on certificates that replaces it.
REPLACED_PERMISSIONS = {
    "sol_laboratory.permission_quality_registration_create_all": "sol_laboratory.permission_accreditation_certificate_create_all",
    "sol_laboratory.permission_quality_registration_edit_all": "sol_laboratory.permission_accreditation_certificate_edit_all",
    "sol_laboratory.permission_quality_registration_archive_all": "sol_laboratory.permission_accreditation_certificate_archive_all",
    "sol_laboratory.permission_quality_registration_delete_all": "sol_laboratory.permission_accreditation_certificate_delete_all",
}
# Records of registrations and their expiry that load without updates, or whose model is gone; the certificate expiry
# replaces them, and registrations take the number of a certificate.
LEFTOVERS = (
    "sol_laboratory.event_recipient_quality_registration_expiry",
    "sol_laboratory.event_quality_registration_expiry",
    "sol_laboratory.scheduled_job_quality_registration_expiry",
    "sol_laboratory.ir_cron_quality_registration_expiry",
    "sol_laboratory.sequence_quality_registration",
)
# The permissions on certificates now name registrations and designations. They load without updates, so their new
# English name is written here; their Vietnamese is loaded again with that of the renamed screen and menu.
RENAMED = {
    "sol_laboratory.permission_accreditation_certificate_create_all": "Create accreditations, registrations and designations",
    "sol_laboratory.permission_accreditation_certificate_edit_all": "Edit accreditations, registrations and designations",
    "sol_laboratory.permission_accreditation_certificate_archive_all": "Archive accreditations, registrations and designations",
    "sol_laboratory.permission_accreditation_certificate_delete_all": "Delete accreditations, registrations and designations",
}


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    _replace_permissions(env)
    for xmlid in LEFTOVERS:
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            env["ir.model.data"].search([("model", "=", record._name), ("res_id", "=", record.id)]).unlink()
            record.unlink()
    parameters = env[MODEL_IR_CONFIG_PARAMETER].sudo()
    days = parameters.get_param(OLD_WARNING_PARAMETER)
    if days is not None:
        parameters.set_param(CERTIFICATE_WARNING_PARAMETER, days)
        parameters.search([("key", "=", OLD_WARNING_PARAMETER)]).unlink()
    for xmlid, name in RENAMED.items():
        record = env.ref(xmlid, raise_if_not_found=False)
        if record:
            record.write({"name": name})
    env.flush_all()
    reload_vietnamese(
        cr,
        "sol_laboratory",
        [
            *((MODEL_PERMISSION, xmlid.split(".", 1)[1]) for xmlid in RENAMED),
            (MODEL_IR_ACTIONS_ACT_WINDOW, "action_medilab_accreditation_certificate"),
            (MODEL_IR_UI_MENU, "menu_accreditation_certificate"),
        ],
    )
    cr.execute(
        """
        DROP TABLE IF EXISTS medilab_quality_registration_parameter_method_rel, medilab_quality_registration,
            medilab_registration_certificate_map CASCADE
        """
    )
    # Registrations and environmental monitoring eligibilities now lock the tests outside their scope too.
    env[MODEL_SAMPLE_TEST]._refresh_open_tests()


def _replace_permissions(env):
    """Give the roles and people that held a permission on registrations the one on certificates, then remove it with
    its external id, as a permission that comes with a module cannot be deleted."""
    for old_xmlid, new_xmlid in REPLACED_PERMISSIONS.items():
        old = env.ref(old_xmlid, raise_if_not_found=False)
        new = env.ref(new_xmlid, raise_if_not_found=False)
        if not old:
            continue
        if new:
            for role in old.role_ids:
                role.permission_ids |= new
            for person in old.person_ids:
                person.permission_ids |= new
        env["ir.model.data"].search([("model", "=", MODEL_PERMISSION), ("res_id", "=", old.id)]).unlink()
        old.unlink()
    env.flush_all()
