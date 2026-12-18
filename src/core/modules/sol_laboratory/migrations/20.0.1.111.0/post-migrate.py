from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST
from odoo.addons.sol_laboratory.models.testing.sample_test import FINISHED_STATUSES


def migrate(cr, _version):
    # Open in-house tests outside the accreditation scope are locked until the Lab Head unlocks them.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env[MODEL_SAMPLE_TEST].search([("status", "not in", FINISHED_STATUSES)])._refresh_accreditation()
