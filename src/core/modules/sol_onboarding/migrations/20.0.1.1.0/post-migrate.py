from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import KIND_SCOPE_LINE, STAGED_TO_REVIEW


def migrate(cr, version):
    """Read the limit of the scope lines staged before limits had rows."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env[MODEL_ONBOARDING_STAGED_RECORD].search(
        [("kind", "=", KIND_SCOPE_LINE), ("state", "=", STAGED_TO_REVIEW)]
    )._rebuild_limits()
