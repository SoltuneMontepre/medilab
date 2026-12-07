import json

from odoo import fields
from odoo.exceptions import UserError
from odoo.http import Controller, Response, request, route

from odoo.addons.sol_assistant.constants.assistant import (
    ROLE_ASSISTANT,
    ROLE_OPERATION,
    ROLE_PERSON,
    TITLE_LENGTH,
    WORKING_MODES,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_CONVERSATION, MODEL_ASSISTANT_MESSAGE
from odoo.addons.sol_assistant.operations.plan import PLAN_UPDATE, plan_steps
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_assistant.services.turn import STATUS_ERROR, Turn
from odoo.addons.sol_laboratory.services.request_env import request_env

# How many conversations the history lists at most.
HISTORY_LIMIT = 100


def conversation_values(conversation):
    return {
        "id": conversation.id,
        "title": conversation.title,
        "mode": conversation.mode,
        "last_used_at": fields.Datetime.to_string(conversation.last_used_at),
    }


def shown_messages(messages):
    """The conversation as the panel shows it: the person's messages, and one reply for all the rounds of a turn, made
    of its latest plan and its texts and steps in order. A step is refused when its operation's answer was an error."""
    shown, steps = [], {}
    for message in messages:
        if message.role == ROLE_PERSON:
            images = [{"id": image.id, "name": image.name} for image in message.image_ids.sorted("id")]
            shown.append({"id": message.id, "role": ROLE_PERSON, "text": message.text or "", "images": images})
            continue
        if message.role == ROLE_OPERATION:
            for answer in message.answers or ():
                if answer.get("status") == STATUS_ERROR and answer["toolUseId"] in steps:
                    steps[answer["toolUseId"]]["state"] = "refused"
            continue
        if not shown or shown[-1]["role"] != ROLE_ASSISTANT:
            shown.append({"id": message.id, "role": ROLE_ASSISTANT, "plan": [], "parts": [], "error": ""})
        parts = shown[-1]["parts"]
        if message.text:
            parts.append({"text": message.text})
        for call in message.calls or ():
            if Turn.operation_name(call["name"]) == PLAN_UPDATE:
                shown[-1]["plan"] = plan_steps(call["input"])
                continue
            step = steps[call["toolUseId"]] = {"name": Turn.operation_name(call["name"]), "state": "done"}
            if not parts or "steps" not in parts[-1]:
                parts.append({"steps": []})
            parts[-1]["steps"].append(step)
    return shown


class AssistantController(Controller):
    """The web's routes of the assistant, for the signed-in person's own conversations."""

    def _conversation(self, conversation_id):
        env = request_env()
        conversation = env[MODEL_ASSISTANT_CONVERSATION].search([("id", "=", conversation_id)], limit=1)
        if not conversation:
            raise UserError(env._("This conversation was not found."))
        return conversation

    @route("/sol_assistant/conversations", type="jsonrpc", auth="user", readonly=True)
    def conversations(self, query=None):
        conversations = request_env()[MODEL_ASSISTANT_CONVERSATION]
        domain = []
        if query:
            domain = ["|", ("title", "ilike", query), ("message_ids.text", "ilike", query)]
        return [conversation_values(found) for found in conversations.search(domain, limit=HISTORY_LIMIT)]

    @route("/sol_assistant/conversations/create", type="jsonrpc", auth="user")
    def create(self):
        env = request_env()
        return conversation_values(env[MODEL_ASSISTANT_CONVERSATION].create({"title": env._("New conversation")}))

    @route("/sol_assistant/conversations/read", type="jsonrpc", auth="user", readonly=True)
    def read(self, conversation_id):
        conversation = self._conversation(conversation_id)
        messages = request_env()[MODEL_ASSISTANT_MESSAGE].search([("conversation_id", "=", conversation.id)])
        return {**conversation_values(conversation), "messages": shown_messages(messages)}

    @route("/sol_assistant/usage", type="jsonrpc", auth="user", readonly=True)
    def usage(self):
        return limits.usage(request_env())

    @route("/sol_assistant/conversations/rename", type="jsonrpc", auth="user")
    def rename(self, conversation_id, title):
        conversation = self._conversation(conversation_id)
        title = " ".join((title or "").split())[:TITLE_LENGTH]
        if title:
            conversation.title = title
        return conversation_values(conversation)

    @route("/sol_assistant/conversations/mode", type="jsonrpc", auth="user")
    def mode(self, conversation_id, mode):
        env = request_env()
        conversation = self._conversation(conversation_id)
        if mode not in WORKING_MODES:
            raise UserError(
                env._("This mode comes in a later version of the assistant. It works in Read only for now.")
            )
        conversation.mode = mode
        return conversation_values(conversation)

    @route("/sol_assistant/conversations/delete", type="jsonrpc", auth="user")
    def delete(self, conversation_id):
        self._conversation(conversation_id).unlink()
        return True

    @route("/sol_assistant/conversations/send", type="http", auth="user", methods=["POST"])
    def send(self, conversation_id, text="", **_files):
        # The turn opens its own transactions, so the answer streams after this request's transaction has ended.
        env = request_env()
        images = [(image.filename or "image", image.read()) for image in request.httprequest.files.getlist("images")]
        turn = Turn(env.registry, env.uid, env.context, int(conversation_id), text, images=images)
        lines = (json.dumps(event).encode() + b"\n" for event in turn.run())
        return Response(lines, mimetype="application/x-ndjson", direct_passthrough=True)
