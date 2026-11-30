from odoo.http import request, route

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_ACT_WINDOW
from odoo.addons.sol_laboratory.services.request_env import request_env
from odoo.addons.web.controllers.action import Action


class MedilabAction(Action):
    @route()
    def load(self, action_id, context=None):
        # Odoo reads the action with full rights; a window action with groups is refused to everyone outside them.
        # Restoring breadcrumbs loads each action through this method too.
        action = super().load(action_id, context=context)
        if action and action.get("type") == MODEL_IR_ACTIONS_ACT_WINDOW:
            window_action = request_env()[MODEL_IR_ACTIONS_ACT_WINDOW].browse(action["id"])
            window_action._check_group_access(debug=bool(request.session.debug))
        return action
