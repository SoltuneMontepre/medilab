from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT


def migrate(cr, _version):
    # Reports issued before Sales started deliveries still wait for theirs: each gets its task to start it, without a
    # notice for an issue already announced. It runs once every module is loaded, so E-commerce gives the task to the
    # order's salesperson, and once the translations are loaded, so the task takes the type's Vietnamese name.
    env = api.Environment(cr, SUPERUSER_ID, {})
    for report in env[MODEL_TEST_REPORT].search([("status", "=", "issued"), ("delivery_started_at", "=", False)]):
        report._create_delivery_task(notify=False)
