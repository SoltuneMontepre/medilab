from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_SUPPORT_REQUEST
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request as ChangeRequestBase
else:
    ChangeRequestBase = object


# Yêu Cầu Thay Đổi: the support request a change was raised from.
class ChangeRequest(models.Model, ChangeRequestBase):
    _inherit = MODEL_CHANGE_REQUEST

    if not TYPE_CHECKING:
        # The customer's support request the change was raised from; empty when the laboratory raised it itself.
        support_request_id = fields.Many2one(
            MODEL_SUPPORT_REQUEST, string="Support Request", readonly=True, copy=False, index="btree_not_null"
        )
