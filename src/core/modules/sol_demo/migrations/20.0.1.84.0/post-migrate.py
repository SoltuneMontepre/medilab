from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_task_names import name_testing_tasks


def migrate(cr, _version):
    # A database seeded earlier kept the demo's testing tasks named in English only.
    name_testing_tasks(api.Environment(cr, SUPERUSER_ID, {}))
