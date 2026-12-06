from odoo import api
from odoo.api import SUPERUSER_ID


def migrate(cr, _version):
    # The UV-Vis came to measure six nitrite samples in one load after an older demo database was created. Its link takes
    # them before the demo data loads the run two of its samples share, which a capacity of 1 refuses.
    env = api.Environment(cr, SUPERUSER_ID, {})
    link = env.ref("sol_demo.demo_machine_method_uvvis_nitrite", raise_if_not_found=False)
    if link:
        link.capacity = 6
