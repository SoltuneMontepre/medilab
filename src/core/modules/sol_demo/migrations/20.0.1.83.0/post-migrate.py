from datetime import date

from odoo import api
from odoo.api import SUPERUSER_ID
from odoo.exceptions import ValidationError

from odoo.addons.sol_commerce.constants.models import MODEL_SERVICE_PACKAGE
from odoo.addons.sol_laboratory.constants.models import MODEL_REGULATION
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# QCVN 01-1:2018/BYT, its replacement and the last day it was in force.
REPLACED = "sol_demo.demo_regulation_qcvn_01_1"
REPLACEMENT = "sol_demo.demo_regulation_qcvn_01_1_2024"
LAST_DAY = date(2025, 6, 30)
# The demo package that follows QCVN 01-1 on domestic water.
PACKAGE = "sol_demo.demo_service_package_heavy_metals_water"


def migrate(cr, _version):
    """Give a database seeded earlier the switch to QCVN 01-1:2024/BYT: the 2018 regulation ends and names its
    replacement, unless someone set either, and the domestic water package follows the 2024 one while it still
    follows the 2018 one and the 2024 one can hold it."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    model = env[MODEL_REGULATION].with_context(active_test=False)
    replaced = reference_as(model, REPLACED, raise_if_not_found=False)
    replacement = reference_as(model, REPLACEMENT, raise_if_not_found=False)
    if not replaced or not replacement:
        return
    if not replaced.superseded_by_id:
        replaced.superseded_by_id = replacement
    if not replaced.valid_until:
        replaced.valid_until = LAST_DAY
    package = reference_as(env[MODEL_SERVICE_PACKAGE], PACKAGE, raise_if_not_found=False)
    if package and package.regulation_id == replaced:
        try:
            with env.cr.savepoint():
                package.regulation_id = replacement
        except ValidationError:
            package.invalidate_recordset(["regulation_id"])
