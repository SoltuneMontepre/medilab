from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_LABORATORY_FOLDER,
    MODEL_SAMPLE,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)


def migrate(cr, _version):
    # Waiting steps that had no task get one now, without a notice, once the translations are loaded, so each task
    # takes its type's Vietnamese name.
    env = api.Environment(cr, SUPERUSER_ID, {"install_mode": True})
    retention = env.ref("sol_laboratory.task_type_sample_retention", raise_if_not_found=False)
    if retention and not retention.deadline_hours:
        retention.deadline_hours = 24
    env[MODEL_CHANGE_REQUEST].search([("status", "=", STATE_REQUESTED)])._open_approval_task()
    env[MODEL_TEST_RESULT]._open_missing_approval_tasks()
    env[MODEL_TEST_REPORT]._open_pending_signing_tasks()
    env[MODEL_LABORATORY_FOLDER]._open_missing_retention_review_tasks()
    samples = env[MODEL_SAMPLE]
    samples.search(samples._disposal_due_domain())._open_disposal_tasks()
