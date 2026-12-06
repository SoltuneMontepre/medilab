from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import KIND_SCOPE_LINE, STAGED_TO_REVIEW


def migrate(cr, version):
    """Read the limit of the scope lines, and score the suggested matches, staged before both were kept."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    to_review = env[MODEL_ONBOARDING_STAGED_RECORD].search([("state", "=", STAGED_TO_REVIEW)])
    to_review.filtered(lambda record: record.kind == KIND_SCOPE_LINE)._rebuild_limits()
    to_review.filtered("match_suggested")._match()
