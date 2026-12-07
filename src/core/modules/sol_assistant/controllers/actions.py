from odoo.exceptions import UserError
from odoo.http import Controller, route

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_laboratory.services.request_env import request_env


class AssistantActionController(Controller):
    """The web's routes on the signed-in person's own actions."""

    def _action(self, env, action_id):
        action = env[MODEL_ASSISTANT_ACTION].search([("id", "=", action_id)], limit=1)
        if not action:
            raise UserError(env._("This change was not found."))
        return action

    @route("/sol_assistant/actions/do", type="jsonrpc", auth="user")
    def do(self, action_id):
        env = request_env()
        action = actions.run(env, self._action(env, action_id).id, check_summary=True)
        return actions.action_values(env, action)

    @route("/sol_assistant/actions/wait", type="jsonrpc", auth="user")
    def wait(self, action_id):
        env = request_env()
        return actions.action_values(env, actions.wait(env, self._action(env, action_id).id))
