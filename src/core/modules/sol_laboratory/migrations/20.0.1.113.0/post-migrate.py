from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD


def migrate(cr, _version):
    # A handover record lists at least one sample: a draft saved without any holds nothing for the customer to sign.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env[MODEL_HANDOVER_RECORD].search([("status", "=", "draft"), ("sample_ids", "=", False)]).unlink()
