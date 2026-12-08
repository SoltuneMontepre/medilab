import json

from odoo import http

from odoo.addons.sol_assistant.constants.assistant import TITLE_LENGTH
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION, MODEL_ASSISTANT_CONVERSATION
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.replies import conversation_read, conversation_values
from odoo.addons.sol_assistant.services.turn import Turn
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.mobile_documents import not_found

# How many conversations the history lists, and how many actions the list of actions gives, at most.
HISTORY_LIMIT = 100
ACTIONS_LIMIT = 100


def turn_answer(turn):
    """The turn's events as one JSON answer once it ends. The turn runs after the request's transaction has ended, as
    on the web, since it opens its own transactions."""

    def body():
        yield json.dumps({"events": list(turn.run())}).encode()

    return http.Response(body(), mimetype="application/json", direct_passthrough=True)


class LaboratoryApiAssistant(http.Controller):
    """The assistant on Medilab Mobile: the person's own conversations and actions, through the services the web's
    routes call."""

    def _conversation(self, env, conversation_id):
        conversation = env[MODEL_ASSISTANT_CONVERSATION].search([("id", "=", conversation_id)], limit=1)
        if not conversation:
            raise not_found(env)
        return conversation

    def _action(self, env, action_id):
        """The person's own action; one they may read as an administrator or an auditor is not theirs to make."""
        action = env[MODEL_ASSISTANT_ACTION].search([("id", "=", action_id), ("user_id", "=", env.uid)], limit=1)
        if not action:
            raise not_found(env)
        return action

    @laboratory_api_route("/assistant/conversations", ["GET"], "listAssistantConversations", permission=False)
    def list_conversations(self, device, _body, q=None):
        domain = ["|", ("title", "ilike", q), ("message_ids.text", "ilike", q)] if q else []
        conversations = device.env[MODEL_ASSISTANT_CONVERSATION].search(domain, limit=HISTORY_LIMIT)
        return {"conversations": [conversation_values(conversation) for conversation in conversations]}

    @laboratory_api_route("/assistant/conversations", ["POST"], "startAssistantConversation", permission=False)
    def start_conversation(self, device, body):
        env = device.env
        values = {"title": env._("New conversation")}
        if (body or {}).get("mode"):
            values["mode"] = body["mode"]
        return conversation_values(env[MODEL_ASSISTANT_CONVERSATION].create(values))

    @laboratory_api_route(
        "/assistant/conversations/<int:conversation_id>", ["GET"], "getAssistantConversation", permission=False
    )
    def get_conversation(self, device, _body, conversation_id):
        return conversation_read(device.env, self._conversation(device.env, conversation_id))

    @laboratory_api_route(
        "/assistant/conversations/<int:conversation_id>", ["PATCH"], "changeAssistantConversation", permission=False
    )
    def change_conversation(self, device, body, conversation_id):
        conversation = self._conversation(device.env, conversation_id)
        title = " ".join((body.get("title") or "").split())[:TITLE_LENGTH]
        if title:
            conversation.title = title
        if body.get("mode"):
            conversation.mode = body["mode"]
        return conversation_values(conversation)

    @laboratory_api_route(
        "/assistant/conversations/<int:conversation_id>", ["DELETE"], "deleteAssistantConversation", permission=False
    )
    def delete_conversation(self, device, _body, conversation_id):
        self._conversation(device.env, conversation_id).unlink()

    @laboratory_api_route(
        "/assistant/conversations/<int:conversation_id>/messages",
        ["POST"],
        "sendAssistantMessage",
        permission=False,
    )
    def send_message(self, device, body, conversation_id, idempotency_key=None):
        env = device.env
        conversation = self._conversation(env, conversation_id)
        references = body.get("references") or []
        return turn_answer(
            Turn(env.registry, env.uid, env.context, conversation.id, body["text"], references=references)
        )

    @laboratory_api_route("/assistant/actions", ["GET"], "listAssistantActions", permission=False)
    def list_actions(self, device, _body, state=None):
        env = device.env
        domain = [("user_id", "=", env.uid)] + ([("state", "=", state)] if state else [])
        found = env[MODEL_ASSISTANT_ACTION].search(domain, limit=ACTIONS_LIMIT)
        return {
            "actions": [
                {
                    **actions.action_values(env, action),
                    "conversation": conversation_values(action.conversation_id) if action.conversation_id else None,
                }
                for action in found
            ]
        }

    @laboratory_api_route("/assistant/actions/<int:action_id>/do", ["POST"], "doAssistantAction", permission=False)
    def do_action(self, device, _body, action_id):
        """Make the action, then answer the assistant going on with the turn after it, as the web's Do it does."""
        env = device.env
        action = self._action(env, action_id)
        return turn_answer(Turn(env.registry, env.uid, env.context, action.conversation_id.id, "", action_id=action.id))

    @laboratory_api_route("/assistant/actions/<int:action_id>/wait", ["POST"], "waitAssistantAction", permission=False)
    def wait_action(self, device, _body, action_id):
        env = device.env
        return actions.action_values(env, actions.wait(env, self._action(env, action_id).id))
