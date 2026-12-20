from typing import TYPE_CHECKING

import werkzeug.exceptions

from odoo import models
from odoo.http import request

from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_IR_HTTP, MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.services.request_env import request_env

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_http as IrHttpBase
else:
    IrHttpBase = object

# Where a customer orders, follows orders and asks for support.
CUSTOMER_ROUTES = ("/catalog", "/cart", "/orders", "/support")


# HTTP
class IrHttp(models.AbstractModel, IrHttpBase):
    _inherit = MODEL_IR_HTTP

    @classmethod
    def _pre_dispatch(cls, rule, args):
        """A subcontractor's person who is no customer's is sent from the customer's pages to their portal home."""
        super()._pre_dispatch(rule, args)
        if not rule.rule.startswith(CUSTOMER_ROUTES):
            return
        env = request_env()
        if env[MODEL_SUBCONTRACT_DISPATCH]._portal_subcontractors(env.user) and not env[MODEL_CUSTOMER]._of_user(
            env.user
        ):
            werkzeug.exceptions.abort(request.redirect("/my"))
