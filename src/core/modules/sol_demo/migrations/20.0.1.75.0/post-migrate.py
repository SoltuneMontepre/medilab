from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_demo.demo_result_files import require_raw_data, seed_result_files


def migrate(cr, _version):
    # Results read their value from raw data files after an older demo database was created: its AAS machines get the
    # AAS format and the bottled water sample its raw data file, as a new demo database has.
    env = api.Environment(cr, SUPERUSER_ID, {})
    if env.ref("sol_demo.demo_laboratory_folder_bottled_water_testing_raw", raise_if_not_found=False):
        seed_result_files(env)
        require_raw_data(env)
