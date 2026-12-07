"""A turn answers one message of the person: it gives the model the conversation and the operations of the mode, runs
the operations the model calls and streams the answer. No database transaction is open while the model answers."""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

from odoo import api, fields

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_OPEN_STATES,
    CALL_SECONDS,
    ROLE_ASSISTANT,
    ROLE_OPERATION,
    ROLE_PERSON,
    TURN_ROUNDS,
    TURN_SECONDS,
)
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_assistant.services import actions, limits
from odoo.addons.sol_assistant.services.actions import REFUSALS
from odoo.addons.sol_assistant.services.answers import open_question, repeated, settled, typed_references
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
from odoo.addons.sol_assistant.services.questions import question_of
from odoo.addons.sol_assistant.services.records import chips, kept_records
from odoo.addons.sol_assistant.services.turn import events
from odoo.addons.sol_assistant.services.turn.dispatch import CallScope, dispatch
from odoo.addons.sol_assistant.services.turn.history import History
from odoo.addons.sol_assistant.services.turn.intake import (
    TurnRefused,
    checked_images,
    checked_references,
    checked_text,
    keep_message,
    named_ids,
)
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
    """One message of the person and the assistant's answer to it, or the change they made with Do it and the
    assistant going on after it."""

    def __init__(
        self, registry, uid, context, conversation_id, text, images=(), client=None, action_id=None, references=()
    ):
        self.registry = registry
        self.uid = uid
        self.context = dict(context)
        self.conversation_id = conversation_id
        self.text = text
        # The images added to the message, as (file name, content) pairs.
        self.images = list(images)
        # The records the message names, as model and id, such as the suggestion the person chose.
        self.references = list(references)
        # The records the message names, checked, with those a typed answer to the open question chose.
        self.named = []
        # The question the message answers, which the model may not ask again in this turn.
        self.answered = None
        self.client = client
        # The action the person made with Do it, which the turn makes and then goes on after.
        self.action_id = action_id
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

    def decide(self):
        """Make the action with Do it, once: its card's events, then, when this call made it, the person's message
        that goes on with the turn and the start of the reply, kept in the same transaction. An action already made,
        or one shown again because its change differs now, does not go on."""
        with self.environment() as env:
            conversation = self.conversation(env)
            found = env[MODEL_ASSISTANT_ACTION].search(
                [("id", "=", self.action_id), ("conversation_id", "=", conversation.id), ("user_id", "=", env.uid)],
                limit=1,
            )
            if not found:
                raise TurnRefused(env._("This change was not found."))
            try:
                action = actions.locked(env, found.id)
                made = action.state in ACTION_OPEN_STATES
                if made:
                    action = actions.run(env, action.id, check_summary=True)
            except REFUSALS as refusal:
                raise TurnRefused(actions.shown_refusal(env, refusal)) from refusal
            decided = [events.action(actions.action_values(env, action))]
            if not made or action.state in ACTION_OPEN_STATES:
                return decided, False
            conversation.last_used_at = fields.Datetime.now()
            message = self.messages(env).create(
                {"conversation_id": conversation.id, "role": ROLE_PERSON, "action_id": action.id}
            )
            at = fields.Datetime.to_string(message.create_date)
            return [
                *decided,
                events.person(message.id, "", [], at, action.id),
                events.reply(f"reply-{message.id}", at),
            ], True

    def start(self):
        """Check the message and the limits and keep the message, before anything is sent; then read the
        conversation as the model is given it. A turn that goes on after Do it has its message kept already."""
        with self.environment() as env:
            conversation = self.conversation(env)
            if self.action_id is None:
                text = checked_text(env, self.text)
                if not text and not self.images:
                    raise TurnRefused(env._("Write a message first."))
                images = checked_images(env, self.images)
                self.answered = open_question(self.messages(env).search([("conversation_id", "=", conversation.id)]))
                references = self.named = checked_references(env, self.references) or checked_references(
                    env, typed_references(env, self.answered, text)
                )
            self.limits = limits.daily_limits(env)
            if refusal := limits.refusal(env, self.limits):
                raise TurnRefused(refusal)
            if self.client is None:
                if not BedrockClient.configured():
                    raise AssistantUnavailable(REASON_NOT_SET_UP)
                self.client = BedrockClient(env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("assistant_model"))
            if self.action_id is None:
                keep_message(self.messages(env), conversation, text, images, references)
            self.title = conversation.title
            self.offered = offered_operations(env, conversation.mode)
            self.labels = {name: operation.labels_in(env) for name, operation in self.offered.items()}
            stored = self.messages(env).search([("conversation_id", "=", conversation.id)])
            answers = [answer for message in stored for answer in message.answers or ()]
            now = actions.current(env, answers)
            self.history = History(stored, turn_context(env, conversation.mode), now)
            self.scope = CallScope(conversation.id, conversation.mode)
            for answer in answers:
                self.scope.learn(actions.answer_now(answer, now))
            self.scope.known_ids |= named_ids(env, stored)

    def left(self):
        return self.deadline - time.monotonic()

    def run(self) -> Iterator[dict]:
        """The turn's events: its title, the answer's text as it is written, the operations it runs, an error, and its
        end. A turn after Do it starts with the action's card, and goes on only when it made the action."""
        if self.action_id is not None:
            try:
                decided, going_on = self.decide()
            except TurnRefused as refused:
                yield events.error(str(refused))
                return
            yield from decided
            if not going_on:
                return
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
                # A turn that asks the person a question ends with it.
                if (yield from self.call(answered.calls)):
                    stopped = False
                    break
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
        """Run the model's calls, each in its own transaction, and keep their answers; whether one asks the person a
        question."""
        answers = []
        for call in calls:
            operation = self.offered.get(call["operation"])
            labels = self.labels.get(call["operation"], (call["operation"], call["operation"]))
            yield from events.call_started(operation, call, labels)
            answer = dispatch(self.environment, self.offered, call, self.scope)
            if self.named:
                with self.environment(commit=False) as env:
                    answer = settled(env, answer, self.named)
            answer = repeated(answer, self.answered)
            self.scope.learn(answer)
            answers.append(answer)
            shown = []
            if answer.get("records"):
                with self.environment(commit=False) as env:
                    shown = chips(env, kept_records(env, answer["records"]))
            yield from events.call_answered(operation, call, labels, answer, shown)
        self.keep({"role": ROLE_OPERATION, "answers": answers})
        self.history.add(ROLE_OPERATION, [{"answer": answer} for answer in answers])
        return any(question_of(answer) for answer in answers)
