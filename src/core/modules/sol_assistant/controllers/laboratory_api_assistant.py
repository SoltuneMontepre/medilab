import json

from odoo import api, http
from odoo.exceptions import UserError

from odoo.addons.sol_assistant.constants.assistant import TITLE_LENGTH
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
    MODEL_ASSISTANT_STARTER,
)
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.parts import action_cancel, tagging
from odoo.addons.sol_assistant.services.replies import answered_again, conversation_read, conversation_values
from odoo.addons.sol_assistant.services.turn import Turn
from odoo.addons.sol_assistant.services.turn.intake import Phone, SentAgain
from odoo.addons.sol_laboratory.constants.laboratory_files import IDEMPOTENCY_CONFLICT
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.mobile_documents import not_found

# How many conversations the history lists, and how many actions the list of actions gives, at most.
HISTORY_LIMIT = 100
ACTIONS_LIMIT = 100


def turn_answer(turn, device=None, key=None):
    """The turn's events as one JSON answer once it ends. The turn runs after the request's transaction has ended, as
    on the web, since it opens its own transactions. A message another request with the same key kept meanwhile is
    answered with that request's turn, read in a transaction of its own."""

    def body():
        try:
            events = list(turn.run())
        except SentAgain:
            with turn.registry.cursor() as cr:
                env = api.Environment(cr, turn.uid, turn.context)
                events = answered_again(env, env[MODEL_ASSISTANT_MESSAGE]._created_with_key(device, key))
        yield json.dumps({"events": events}).encode()

    return http.Response(body(), mimetype="application/json", direct_passthrough=True)


def chosen_of(env, body):
    """The ids of the plan card's changes the body's `chosen` lists; None, for all of them, when it is not sent."""
    chosen = (body or {}).get("chosen")
    if chosen is None:
        return None
    if not isinstance(chosen, list) or not all(isinstance(item, int) for item in chosen):
        raise UserError(env._("The ticked changes were not understood."))
    return chosen


class LaboratoryApiAssistant(http.Controller):
    """The assistant on Medilab Mobile: the person's own conversations and actions, through the services the web's
    routes call, with the phone as the origin of the actions its turns propose."""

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
        """Send the message and answer its turn, once per Idempotency-Key: a message the phone sends again is answered
        with the turn of the first, and the same key with another conversation is refused."""
        env = device.env
        conversation = self._conversation(env, conversation_id)
        sent = env[MODEL_ASSISTANT_MESSAGE]._created_with_key(device, idempotency_key)
        if sent and sent.conversation_id != conversation:
            raise LaboratoryFileError(
                IDEMPOTENCY_CONFLICT, env._("This Idempotency-Key was already sent with another request.")
            )
        if sent:
            return {"events": answered_again(env, sent)}
        turn = Turn(
            env.registry,
            env.uid,
            env.context,
            conversation.id,
            body["text"],
            references=body.get("references") or [],
            phone=Phone(device.id, idempotency_key),
        )
        return turn_answer(turn, device, idempotency_key)

    @laboratory_api_route("/assistant/records", ["GET"], "findAssistantRecords", permission=False)
    def find_records(self, device, _body, q=None):
        """The records the text typed after @ names that the person may tag, each as a chip."""
        return {"records": tagging.search(device.env, q or "")}

    @laboratory_api_route("/assistant/starters", ["GET"], "listAssistantStarters", permission=False)
    def list_starters(self, device, _body):
        """The messages a new conversation offers to send, as the web's panel offers them."""
        return {"starters": device.env[MODEL_ASSISTANT_STARTER]._offered()}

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
    def do_action(self, device, body, action_id):
        """Make the action with the warnings the person ticked and, for a plan card, only the changes they kept ticked,
        then answer the assistant going on with the turn after it, as the web's Do it does."""
        env = device.env
        action = self._action(env, action_id)
        turn = Turn(
            env.registry,
            env.uid,
            env.context,
            action.conversation_id.id,
            "",
            action_id=action.id,
            acknowledged=(body or {}).get("acknowledged") or [],
            chosen=chosen_of(env, body),
            phone=Phone(device.id),
        )
        return turn_answer(turn)

    @laboratory_api_route("/assistant/actions/<int:action_id>/wait", ["POST"], "waitAssistantAction", permission=False)
    def wait_action(self, device, _body, action_id):
        env = device.env
        return actions.action_values(env, actions.wait(env, self._action(env, action_id).id))

    @laboratory_api_route(
        "/assistant/actions/<int:action_id>/cancel", ["POST"], "cancelAssistantAction", permission=False
    )
    def cancel_action(self, device, _body, action_id):
        env = device.env
        return actions.action_values(env, action_cancel.cancel(env, self._action(env, action_id).id))

    @laboratory_api_route(
        "/assistant/actions/<int:action_id>/signed", ["POST"], "endAssistantSigning", permission=False
    )
    def end_signing(self, device, _body, action_id):
        """The end of the document's signing screen a sign step opened: the action is done when the person's
        signature now stands on the document, and cancelled otherwise."""
        env = device.env
        return actions.action_values(env, actions.end_signing(env, self._action(env, action_id).id))
