import json

from odoo.exceptions import UserError
from odoo.http import Controller, Response, request, route

from odoo.addons.sol_assistant.constants.assistant import MODES, TITLE_LENGTH
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_CONVERSATION, MODEL_ASSISTANT_LIMIT_REQUEST
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_assistant.services.replies import conversation_read, conversation_values
from odoo.addons.sol_assistant.services.turn import Turn
from odoo.addons.sol_laboratory.services.request_env import request_env

# How many conversations the history lists at most.
HISTORY_LIMIT = 100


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
    def create(self, mode=None):
        env = request_env()
        values = {"title": env._("New conversation")}
        if mode in MODES:
            values["mode"] = mode
        return conversation_values(env[MODEL_ASSISTANT_CONVERSATION].create(values))

    @route("/sol_assistant/conversations/read", type="jsonrpc", auth="user", readonly=True)
    def read(self, conversation_id):
        return conversation_read(request_env(), self._conversation(conversation_id))

    @route("/sol_assistant/usage", type="jsonrpc", auth="user", readonly=True)
    def usage(self):
        return limits.usage(request_env())

    @route("/sol_assistant/limit/request", type="jsonrpc", auth="user")
    def limit_request(self, reason=None):
        """Ask administrators for more of today's assistant; a second call the same day returns the open request."""
        env = request_env()
        return {"request": env[MODEL_ASSISTANT_LIMIT_REQUEST]._request(reason)._values(), "usage": limits.usage(env)}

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
        if mode not in MODES:
            raise UserError(env._("There is no mode %s.", mode))
        conversation.mode = mode
        return conversation_values(conversation)

    @route("/sol_assistant/conversations/stop", type="jsonrpc", auth="user")
    def stop(self, conversation_id):
        # sudo: the field is the turn's; the conversation was found as the person's own.
        self._conversation(conversation_id).sudo().stop_requested = True
        return True

    @route("/sol_assistant/conversations/delete", type="jsonrpc", auth="user")
    def delete(self, conversation_id):
        self._conversation(conversation_id).unlink()
        return True

    @route("/sol_assistant/conversations/send", type="http", auth="user", methods=["POST"])
    def send(self, conversation_id, text="", references="[]", **_files):
        # The turn opens its own transactions, so the answer streams after this request's transaction has ended.
        env = request_env()
        files = request.httprequest.files
        images = [(image.filename or "image", image.read()) for image in files.getlist("images")]
        documents = [(document.filename or "file", document.read()) for document in files.getlist("files")]
        try:
            named = json.loads(references or "[]")
        except ValueError:
            named = []
        turn = Turn(
            env.registry,
            env.uid,
            env.context,
            int(conversation_id),
            text,
            images=images,
            references=named,
            documents=documents,
        )
        lines = (json.dumps(event).encode() + b"\n" for event in turn.run())
        return Response(lines, mimetype="application/x-ndjson", direct_passthrough=True)
