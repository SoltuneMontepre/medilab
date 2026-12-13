from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_handover_signatures import sign_split_samples
from odoo.addons.sol_demo.demo_orders import seed_request_orders
from odoo.addons.sol_demo.demo_sample_portions import seed_sample_portions
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_PORTION


def migrate(cr, _version):
    # A sample split into three portions came after an older demo database was created: its data files have just
    # created it, and here it gets its portions and its request the order every demo request has, as on a new demo
    # database. Requests people created since the installation get no order. The customer signs the draft handover
    # records of the samples already split, so their labels print.
    env = api.Environment(cr, SUPERUSER_ID, {})
    seed_sample_portions(env)
    request = env.ref("sol_demo.demo_test_request_portions", raise_if_not_found=False)
    if request:
        seed_request_orders(env, request)
    sign_split_samples(env, env[MODEL_SAMPLE_PORTION].search([]).sample_id)
