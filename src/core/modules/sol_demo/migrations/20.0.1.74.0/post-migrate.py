import os

from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_orders import seed_request_orders
from odoo.addons.sol_demo.demo_plan_revisions import seed_plan_revisions
from odoo.addons.sol_demo.demo_signatures import close_signing_windows, seed_signatures
from odoo.addons.sol_demo.hooks import DEFAULT_DEMO_PASSWORD, DEMO_PASSWORD_VARIABLE


def migrate(cr, _version):
    # GC-06 came after an older demo database was created: it gets the urgent test without a slot before its due date,
    # received and handed over as on a new demo database, the orders of its requests for the Sales warning, and the
    # password of its tester's login, which an install gives every demo user.
    env = api.Environment(cr, SUPERUSER_ID, {})
    env.ref("sol_demo.demo_res_users_gc_6_tester").password = (
        os.environ.get(DEMO_PASSWORD_VARIABLE) or DEFAULT_DEMO_PASSWORD
    )
    seed_signatures(env)
    try:
        seed_plan_revisions(env)
        seed_request_orders(env)
    finally:
        close_signing_windows(env)
