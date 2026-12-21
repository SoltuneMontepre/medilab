import json

from odoo.exceptions import UserError
from odoo.http import Controller, Response, route

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.turn.turn import Turn
from odoo.addons.sol_laboratory.services.request_env import request_env


def ticks(env, acknowledged):
    """The positions the form field `acknowledged` lists."""
    try:
        positions = json.loads(acknowledged or "[]")
    except ValueError:
        positions = None
    if not isinstance(positions, list) or not all(isinstance(item, int) for item in positions):
        raise UserError(env._("The ticked warnings were not understood."))
    return positions


def chosen_lines(env, chosen):
    """The ids of the plan card's changes the form field `chosen` lists; None, for all of them, when it is not sent."""
    if chosen is None:
        return None
    try:
        ids = json.loads(chosen)
    except ValueError:
        ids = None
    if not isinstance(ids, list) or not all(isinstance(item, int) for item in ids):
        raise UserError(env._("The ticked changes were not understood."))
    return ids


class AssistantActionController(Controller):
    """The web's routes on the signed-in person's own actions."""

    def _action(self, env, action_id):
        """The person's own action; one they may read as an administrator or an auditor is not theirs to make."""
        action = env[MODEL_ASSISTANT_ACTION].search([("id", "=", action_id), ("user_id", "=", env.uid)], limit=1)
        if not action:
            raise UserError(env._("This change was not found."))
        return action

    @route("/sol_assistant/actions/do", type="http", auth="user", methods=["POST"])
    def do(self, action_id, acknowledged="[]", chosen=None):
        """Make the action, then stream the assistant going on with the turn after it, as the send route streams.
        `acknowledged` is a JSON list of the positions of the warnings the person ticked, and `chosen`, for a plan
        card, a JSON list of the ids of the changes they kept ticked."""
        env = request_env()
        action = self._action(env, int(action_id))
        turn = Turn(
            env.registry,
            env.uid,
            env.context,
            action.conversation_id.id,
            "",
            action_id=action.id,
            acknowledged=ticks(env, acknowledged),
            chosen=chosen_lines(env, chosen),
        )
        lines = (json.dumps(event).encode() + b"\n" for event in turn.run())
        return Response(lines, mimetype="application/x-ndjson", direct_passthrough=True)

    @route("/sol_assistant/actions/signed", type="jsonrpc", auth="user")
    def signed(self, action_id):
        """The end of a document's signing dialog the sign card opened: the action is done when the person's
        signature now stands on the document, and cancelled otherwise."""
        env = request_env()
        return actions.action_values(env, actions.end_signing(env, self._action(env, action_id).id))

    @route("/sol_assistant/actions/wait", type="jsonrpc", auth="user")
    def wait(self, action_id):
        env = request_env()
        return actions.action_values(env, actions.wait(env, self._action(env, action_id).id))
