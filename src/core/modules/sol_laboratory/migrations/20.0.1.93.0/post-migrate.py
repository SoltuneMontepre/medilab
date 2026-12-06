from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD


def migrate(cr, _version):
    # A way whose method has steps takes their total as its duration.
    env = api.Environment(cr, SUPERUSER_ID, {})
    ways = env[MODEL_PARAMETER_METHOD].with_context(active_test=False).search([("method_id.step_ids", "!=", False)])
    env.add_to_compute(ways._fields["duration_minutes"], ways)
    ways._recompute_recordset(["duration_minutes"])
