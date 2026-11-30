from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import AccessError

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_ACT_WINDOW, MODEL_IR_MODEL_DATA

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_act_window as IrActionsActWindowBase
else:
    IrActionsActWindowBase = object

# Odoo's Technical Features group, which counts only in developer mode.
TECHNICAL_FEATURES_GROUP = "base.group_no_one"


# Màn Hình
class IrActionsActWindow(models.Model, IrActionsActWindowBase):
    _inherit = MODEL_IR_ACTIONS_ACT_WINDOW

    def _check_group_access(self, debug=False):
        # A window action with groups opens only for their users, counted the way Odoo counts them for menus, so a
        # screen whose menu is hidden from someone is not opened from its address either.
        self.ensure_one()
        groups = self.sudo().group_ids
        if not groups:
            return
        user = self.env.user
        user_group_ids = set(user._get_group_ids())
        if not debug or not user._is_regular():
            technical_features = self.env[MODEL_IR_MODEL_DATA]._xmlid_to_res_id(
                TECHNICAL_FEATURES_GROUP, raise_if_not_found=False
            )
            user_group_ids.discard(technical_features)
        if user_group_ids.isdisjoint(groups.ids):
            raise AccessError(self.env._("You are not allowed to open this screen."))
