"""A turn answers one message of the person: it gives the model the conversation and the operations of the mode, runs
the operations the model calls and streams the answer. No database transaction is open while the model answers."""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

from odoo import api

from odoo.addons.sol_assistant.constants.assistant import (
    CALL_SECONDS,
    ROLE_ASSISTANT,
    ROLE_OPERATION,
    TURN_ROUNDS,
    TURN_SECONDS,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_CONVERSATION, MODEL_ASSISTANT_MESSAGE
from odoo.addons.sol_assistant.services import actions, limits
from odoo.addons.sol_assistant.services.bedrock_client import (
    REASON_BUSY,
    REASON_NOT_SET_UP,
    REASON_REFUSED,
    REASON_TIMED_OUT,
    REASON_UNREACHABLE,
    AssistantUnavailable,
    BedrockClient,
)
from odoo.addons.sol_assistant.services.instructions import RULES, turn_context
from odoo.addons.sol_assistant.services.operations import offered_operations
from odoo.addons.sol_assistant.services.turn import events
from odoo.addons.sol_assistant.services.turn.dispatch import CallScope, dispatch
from odoo.addons.sol_assistant.services.turn.history import History
from odoo.addons.sol_assistant.services.turn.intake import TurnRefused, checked_images, checked_text, keep_message
from odoo.addons.sol_assistant.services.turn.stream import stream_round
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS

_logger = logging.getLogger(__name__)


def unavailable_message(env, error):
    """Why the assistant did not answer, in a short phrase of the person's language."""
    reasons = {
        REASON_NOT_SET_UP: env._("it is not set up"),
        REASON_TIMED_OUT: env._("Bedrock took too long to answer"),
        REASON_UNREACHABLE: env._("Bedrock cannot be reached"),
        REASON_BUSY: env._("Bedrock is busy, try again shortly"),
        REASON_REFUSED: env._("Bedrock refused the request"),
    }
    return env._("The model is unavailable: %s.", reasons.get(error.reason, env._("Bedrock failed")))


class Turn:
    """One message of the person and the assistant's answer to it."""

    def __init__(self, registry, uid, context, conversation_id, text, images=(), client=None):
        self.registry = registry
        self.uid = uid
        self.context = dict(context)
        self.conversation_id = conversation_id
        self.text = text
        # The images added to the message, as (file name, content) pairs.
        self.images = list(images)
        self.client = client
        self.deadline = time.monotonic() + TURN_SECONDS

    @contextmanager
    def environment(self, commit=True):
        """The person's environment in a transaction of its own, committed at the end, or rolled back."""
        with self.registry.cursor() as cr:
            try:
                yield api.Environment(cr, self.uid, self.context)
            finally:
                if not commit:
                    cr.rollback()

    def conversation(self, env):
        conversation = env[MODEL_ASSISTANT_CONVERSATION].search([("id", "=", self.conversation_id)], limit=1)
        if not conversation:
            raise TurnRefused(env._("This conversation was not found."))
        return conversation

    def messages(self, env):
        # sudo: a person reads their messages but only the turn writes them, after it found the conversation as theirs.
        return env[MODEL_ASSISTANT_MESSAGE].sudo()

    def keep(self, values):
        """Keep a message of the turn in the conversation."""
        with self.environment() as env:
            self.messages(env).create({"conversation_id": self.conversation(env).id, **values})

    def start(self):
        """Check the message and the limits and keep the message, before anything is sent; then read the
        conversation as the model is given it."""
        with self.environment() as env:
            text = checked_text(env, self.text)
            if not text and not self.images:
                raise TurnRefused(env._("Write a message first."))
            images = checked_images(env, self.images)
            conversation = self.conversation(env)
            self.limits = limits.daily_limits(env)
            if refusal := limits.refusal(env, self.limits):
                raise TurnRefused(refusal)
            if self.client is None:
                if not BedrockClient.configured():
                    raise AssistantUnavailable(REASON_NOT_SET_UP)
                self.client = BedrockClient(env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_model"))
            keep_message(self.messages(env), conversation, text, images)
            self.title = conversation.title
            self.offered = offered_operations(env, conversation.mode)
            self.labels = {name: operation.label_in(env) for name, operation in self.offered.items()}
            stored = self.messages(env).search([("conversation_id", "=", conversation.id)])
            answers = [answer for message in stored for answer in message.answers or ()]
            now = actions.current(env, answers)
            self.history = History(stored, turn_context(env, conversation.mode), now)
            self.scope = CallScope(conversation.id, conversation.mode)
            for answer in answers:
                self.scope.learn(actions.answer_now(answer, now))

    def left(self):
        return self.deadline - time.monotonic()

    def run(self) -> Iterator[dict]:
        """The turn's events: its title, the answer's text as it is written, the operations it runs, an error, and its
        end."""
        try:
            self.start()
        except TurnRefused as refused:
            yield events.error(str(refused))
            return
        except AssistantUnavailable as error:
            with self.environment(commit=False) as env:
                yield events.error(unavailable_message(env, error))
            return
        yield events.title(self.title)
        stopped = True
        try:
            for _round in range(TURN_ROUNDS):
                if self.left() <= 0:
                    break
                answered = yield from self.ask()
                if answered.stop is None:
                    break
                if not answered.calls_operations:
                    stopped = False
                    break
                yield from self.call(answered.calls)
        except AssistantUnavailable as error:
            with self.environment(commit=False) as env:
                _logger.info("The assistant was unavailable: %s", error)
                yield events.error(unavailable_message(env, error))
            return
        if stopped:
            with self.environment(commit=False) as env:
                note = env._("I stopped here, because the answer took too long. Ask me to go on.")
            self.keep({"role": ROLE_ASSISTANT, "text": note})
            yield events.text(f"\n\n{note}")
        with self.environment(commit=False) as env:
            yield events.done(limits.usage(env, self.limits))

    def ask(self):
        """One call of the model, streamed; keeps its message and counts the tokens it used. Calls it made after the
        turn's time ran out are not kept, as they do not run."""
        timeout = max(1, min(CALL_SECONDS, int(self.left())))
        answered = yield from stream_round(
            self.client, RULES, self.history.for_call(), list(self.offered.values()), timeout, self.deadline
        )
        calls = answered.calls if answered.stop is not None else []
        text = "".join(answered.text)
        usage = answered.usage
        with self.environment() as env:
            self.messages(env).create(
                {
                    "conversation_id": self.conversation(env).id,
                    "role": ROLE_ASSISTANT,
                    "text": text,
                    "calls": calls or False,
                    "input_tokens": usage["input"] + usage["cache_read"] + usage["cache_write"],
                    "output_tokens": usage["output"],
                }
            )
            limits.count(env, self.limits.day, limits.counted(usage))
        self.history.add(ROLE_ASSISTANT, ([{"text": text}] if text else []) + [{"call": call} for call in calls])
        return answered

    def call(self, calls):
        """Run the model's calls, each in its own transaction, and keep their answers."""
        answers = []
        for call in calls:
            operation = self.offered.get(call["operation"])
            label = self.labels.get(call["operation"], call["operation"])
            yield from events.call_started(operation, call, label)
            answer = dispatch(self.environment, self.offered, call, self.scope)
            self.scope.learn(answer)
            answers.append(answer)
            yield from events.call_answered(operation, call, label, answer)
        self.keep({"role": ROLE_OPERATION, "answers": answers})
        self.history.add(ROLE_OPERATION, [{"answer": answer} for answer in answers])
