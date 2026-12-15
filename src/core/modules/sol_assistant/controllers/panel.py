from odoo.fields import Domain
from odoo.http import Controller, route

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.controllers.laboratory_api_assistant import ACTIONS_LIMIT
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.parts import action_cancel, tagging
from odoo.addons.sol_laboratory.services.request_env import request_env

# The records a message carries as tags at most, as the panel sends them.
REFERENCES_LIMIT = 20


class AssistantPanelController(Controller):
    """The web panel's reads of the signed-in person's own actions across their conversations, and of the records they
    may tag in a message."""

    @route("/sol_assistant/actions", type="jsonrpc", auth="user")
    def list_actions(self, state=None):
        """The person's own actions, newest first, in one state when given, each with its conversation."""
        env = request_env()
        domain = Domain("user_id", "=", env.uid)
        if state:
            domain &= Domain("state", "=", state)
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

    @route("/sol_assistant/referenceable", type="jsonrpc", auth="user", readonly=True)
    def referenceable(self):
        """The document types the person may tag."""
        return tagging.referenceable(request_env())

    @route("/sol_assistant/records", type="jsonrpc", auth="user", readonly=True)
    def records(self, query=""):
        """The records a text typed after @ names, each as a chip."""
        return tagging.search(request_env(), query if isinstance(query, str) else "")

    @route("/sol_assistant/records/references", type="jsonrpc", auth="user", readonly=True)
    def references(self, references=None):
        """The records given as {model, id}, each as a chip when the person may read it and its type can be tagged."""
        env = request_env()
        chips = []
        for reference in (references if isinstance(references, list) else [])[:REFERENCES_LIMIT]:
            if not isinstance(reference, dict) or not isinstance(reference.get("model"), str):
                continue
            found = tagging.reference(env, reference["model"], reference.get("id"))
            if found:
                chips.append(found)
        return chips
