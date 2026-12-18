from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_results import seed_started_outside_accreditation


def migrate(cr, _version):
    # The upgrade locks the open tests outside the accreditation scope; the Lab Head unlocks those the demo started.
    env = api.Environment(cr, SUPERUSER_ID, {})
    if env.ref("sol_demo.demo_res_users_lab_head", raise_if_not_found=False):
        seed_started_outside_accreditation(env)
