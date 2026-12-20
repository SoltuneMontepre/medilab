from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_TASK


def migrate(cr, _version):
    # A task on a result, a report or a received sample now belongs to that document's test request as well.
    env = api.Environment(cr, SUPERUSER_ID, {})
    tasks = env[MODEL_TASK].with_context(active_test=False).search([("document_id", "!=", False)])
    env.add_to_compute(tasks._fields["test_request_id"], tasks)
    tasks.flush_recordset(["test_request_id", "test_request_date", "test_request_due"])
