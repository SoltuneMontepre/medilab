from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE


def migrate(cr, _version):
    # A sample rejected at the customer's site kept its tests waiting; a rejected sample gets no testing task.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env[MODEL_SAMPLE].search([("status", "=", "rejected")]).test_ids._cancel()
