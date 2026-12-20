"""The public address of the system that printed documents give, whatever request or job prints them."""

import os

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_CONFIG_PARAMETER
from odoo.addons.sol_laboratory.constants.signing import PUBLIC_URL_VARIABLE


def public_base_url(env):
    """The address set in the environment, without a trailing slash; web.base.url when none is set. Odoo starts
    web.base.url at localhost and changes it only when an administrator signs in, so a server sets the variable."""
    configured = (os.environ.get(PUBLIC_URL_VARIABLE) or "").strip().rstrip("/")
    return configured or env[MODEL_IR_CONFIG_PARAMETER].sudo().get_str("web.base.url")
