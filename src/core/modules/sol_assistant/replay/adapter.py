"""The only part of the replay that knows the turn: how a message or Do it starts one, which model it calls, and the
shape of its events and stored messages. A change of the turn's interface is an edit here."""

from .checks import TurnView
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_assistant.services.bedrock_client import BedrockClient
from odoo.addons.sol_assistant.services.operations import declared_operations
from odoo.addons.sol_assistant.services.turn import Turn

# The stages a model can be chosen for: the turn calls one model for every round.
STAGES = ("default",)


def operation_names():
    return list(declared_operations())


class TurnAdapter:
    """Starts turns as the web routes do and reads what they showed and stored."""

    def __init__(self, registry, models=None):
        self.registry = registry
        self.models = dict(models or {})

    def client(self):
        """The model client of a stage override, or None for the model of the settings."""
        model = self.models.get("default")
        return BedrockClient(model) if model else None

    def open(self, env, mode):
        """A new conversation of the person of `env`, in the mode, as the create route makes it."""
        return env[MODEL_ASSISTANT_CONVERSATION].create({"title": env._("New conversation"), "mode": mode}).id

    def send(self, env, conversation_id, text, references=()):
        turn = Turn(
            self.registry,
            env.uid,
            env.context,
            conversation_id,
            text,
            references=list(references),
            client=self.client(),
        )
        return list(turn.run())

    def do_it(self, env, conversation_id, action_id):
        turn = Turn(self.registry, env.uid, env.context, conversation_id, "", action_id=action_id, client=self.client())
        return list(turn.run())

    def last_message_id(self, env, conversation_id):
        found = (
            env[MODEL_ASSISTANT_MESSAGE]
            .sudo()
            .search([("conversation_id", "=", conversation_id)], order="id desc", limit=1)
        )
        return found.id or 0

    def action_of(self, env, conversation_id, operation):
        """The latest change of the operation the conversation shows for Do it."""
        found = (
            env[MODEL_ASSISTANT_ACTION]
            .sudo()
            .search(
                [
                    ("conversation_id", "=", conversation_id),
                    ("operation", "=", operation),
                    ("state", "in", ("proposed", "waiting")),
                ],
                order="id desc",
                limit=1,
            )
        )
        return found.id or None

    def view(self, env, conversation_id, events, after_message_id):
        """What the turn showed, from its events, and what it called and used, from the messages it stored."""
        view = TurnView()
        for event in events:
            kind = event.get("type")
            if kind == "text" and event.get("text"):
                view.texts.append(event["text"])
            elif kind == "question":
                view.questions.append(event)
            elif kind == "action":
                action = event["action"]
                view.actions[action["id"]] = action
            elif kind == "records":
                view.chips += event.get("records") or []
            elif kind == "error":
                view.errors.append(event.get("message") or "")
        view.texts = ["".join(view.texts)] if view.texts else []
        stored = (
            env[MODEL_ASSISTANT_MESSAGE]
            .sudo()
            .search(
                [("conversation_id", "=", conversation_id), ("id", ">", after_message_id), ("role", "=", "assistant")]
            )
        )
        for message in stored:
            view.calls += [call.get("operation", "") for call in message.calls or ()]
            view.tokens_in += message.input_tokens
            view.tokens_out += message.output_tokens
        return view

    @staticmethod
    def conversation(events):
        """The turn's events as lines for --verbose: the model's text, questions, cards and errors."""
        lines, text = [], []
        for event in events:
            kind = event.get("type")
            if kind == "text":
                text.append(event.get("text") or "")
                continue
            if text:
                lines.append("assistant: " + "".join(text).strip())
                text = []
            if kind == "question":
                offered = [chip.get("name") or chip.get("code") for chip in event.get("records") or ()]
                lines.append(
                    f"question ({event.get('kind')}): {event.get('text')} {offered or event.get('options') or ''}"
                )
            elif kind == "action":
                action = event["action"]
                lines.append(f"card {action.get('label')}: {action.get('state')}")
            elif kind == "error":
                lines.append(f"error: {event.get('message')}")
        if text:
            lines.append("assistant: " + "".join(text).strip())
        return lines
