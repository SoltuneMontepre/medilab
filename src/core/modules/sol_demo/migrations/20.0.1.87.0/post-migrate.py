from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.results import NATURE_DESCRIPTIVE


def migrate(cr, _version):
    # Salmonella detection reports whether the organism is found in the portion tested, so its results are
    # descriptions. The way loads without updates; its type is set here while no result uses it yet.
    env = api.Environment(cr, SUPERUSER_ID, {})
    way = env.ref("sol_demo.demo_parameter_method_salmonella_detection", raise_if_not_found=False)
    if way and not env[MODEL_TEST_RESULT].search_count([("parameter_method_id", "=", way.id)], limit=1):
        way.result_nature = NATURE_DESCRIPTIVE
