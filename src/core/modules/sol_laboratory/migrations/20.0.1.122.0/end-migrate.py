from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_TASK


def migrate(cr, _version):
    # Waiting steps that had no task get one now, once the translations are loaded, so each task takes its type's
    # Vietnamese name. The sample retention type is noupdate, so its new default deadline is set here.
    env = api.Environment(cr, SUPERUSER_ID, {})
    retention = env.ref("sol_laboratory.task_type_sample_retention", raise_if_not_found=False)
    if retention and not retention.deadline_hours:
        retention.deadline_hours = 24
    env[MODEL_TASK]._open_missing_waiting_tasks()
