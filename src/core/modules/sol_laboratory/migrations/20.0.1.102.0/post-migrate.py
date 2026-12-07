from odoo import SUPERUSER_ID, api

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_ROLE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.tasks import CARRY_ACTION
from odoo.addons.sol_laboratory.services.translations import reload_vietnamese

CHANGED = [("ir.model.fields", "field_res_config_settings__sample_delivery_role_id")]


def migrate(cr, _version):
    reload_vietnamese(cr, "sol_laboratory", CHANGED)
    env = api.Environment(cr, SUPERUSER_ID, {})
    role_id = env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("sample_delivery_role_id")
    env[MODEL_TASK_TYPE]._route_to_sample_delivery_role(env[MODEL_ROLE].browse(role_id).exists())
    _backfill_draft_dispatch_tasks(env)


def _backfill_draft_dispatch_tasks(env):
    """Open a carry task, without notifying, for each draft dispatch created before the task type existed."""
    for dispatch in env[MODEL_SUBCONTRACT_DISPATCH].search([("status", "=", "draft")]):
        if not env[MODEL_TASK]._system_tasks_of(dispatch, CARRY_ACTION):
            dispatch.with_context(install_mode=True)._open_carry_task(notify=False)
