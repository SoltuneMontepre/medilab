from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import FINAL_STATUSES


def migrate(cr, _version):
    # A testing task created already assigned, or assigned in a department without a head, gave its sample no
    # folders. The assignees of the open ones get them.
    env = api.Environment(cr, SUPERUSER_ID, {})
    tasks = env[MODEL_TASK]
    env[MODEL_SAMPLE]._follow_assignment(
        tasks.search(
            tasks._testing_domain() & Domain("assignee_id", "!=", False) & Domain("status", "not in", FINAL_STATUSES)
        )
    )
