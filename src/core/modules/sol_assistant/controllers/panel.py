from odoo.http import Controller, route

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.controllers.laboratory_api_assistant import ACTIONS_LIMIT
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.parts import action_cancel
from odoo.addons.sol_laboratory.services.request_env import request_env


class AssistantPanelController(Controller):
    """The web panel's reads of the signed-in person's own actions across their conversations."""

    @route("/sol_assistant/actions", type="jsonrpc", auth="user")
    def list_actions(self, state=None):
        """The person's own actions, newest first, in one state when given, each with its conversation."""
        env = request_env()
        domain = [("user_id", "=", env.uid)] + ([("state", "=", state)] if state else [])
        return [
            {
                **actions.action_values(env, action),
                "conversation_id": action.conversation_id.id or False,
                "conversation_title": action.conversation_id.title or "",
            }
            for action in env[MODEL_ASSISTANT_ACTION].search(domain, limit=ACTIONS_LIMIT)
        ]

    @route("/sol_assistant/actions/cancel", type="jsonrpc", auth="user")
    def cancel_action(self, action_id):
        """Cancel the person's own action they have not made yet; one in another state is given as it is."""
        env = request_env()
        return actions.action_values(env, action_cancel.cancel(env, int(action_id)))
