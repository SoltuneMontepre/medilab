from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_assistant.constants.settings import (
    DEFAULT_LABORATORY_LIMIT,
    DEFAULT_PERSON_LIMIT,
    LABORATORY_LIMIT_PARAMETER,
    PERSON_LIMIT_PARAMETER,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_IR_CONFIG_PARAMETER

# The daily limits stored at their earlier defaults take the new defaults; a limit an administrator chose stays.
EARLIER_DEFAULTS = {
    PERSON_LIMIT_PARAMETER: ("500000", DEFAULT_PERSON_LIMIT),
    LABORATORY_LIMIT_PARAMETER: ("10000000", DEFAULT_LABORATORY_LIMIT),
}


def migrate(cr, _version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    parameters = env[MODEL_IR_CONFIG_PARAMETER]
    for key, (earlier, default) in EARLIER_DEFAULTS.items():
        if parameters.get_param(key) == earlier:
            parameters.set_param(key, str(default))
