"""A turn answers one message of the person: it gives the model the conversation and the operations of the mode, runs
the operations the model calls and streams the answer. No database transaction is open while the model answers."""

import json
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

from odoo import api, fields
from odoo.exceptions import ConcurrencyError

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_CANCELLED,
    ACTION_DONE,
    ACTION_OPEN_STATES,
    ACTION_SKIPPED,
    AREAS_PER_TURN,
    CALL_SECONDS,
    MODE_READ_ONLY,
    ORIGIN_PHONE,
    ORIGIN_WEB,
    PLAN_LINES,
    RETRY_PAUSE_SECONDS,
    ROLE_ASSISTANT,
    ROLE_OPERATION,
    ROLE_PERSON,
    STOP_READ_SECONDS,
    TURN_ROUNDS,
    TURN_SECONDS,
)
from odoo.addons.sol_assistant.constants.guide import (
    GUIDE_WHERE,
    HELP_OPERATIONS,
    LOOKUPS,
    PROFILE_ADMINISTRATOR,
    QUESTION_ASK,
    RECENT_MESSAGES,
    TOOLS_MORE,
)
from odoo.addons.sol_assistant.constants.models import (
    MODEL_ASSISTANT_ACTION,
    MODEL_ASSISTANT_CONVERSATION,
    MODEL_ASSISTANT_MESSAGE,
)
from odoo.addons.sol_assistant.services import actions, limits
from odoo.addons.sol_assistant.services.actions import REFUSALS
from odoo.addons.sol_assistant.services.answers import asking, repeated, settled, typed_references
from odoo.addons.sol_assistant.services.bedrock_client import (
    REASON_BUSY,
    REASON_NOT_SET_UP,
    REASON_REFUSED,
    REASON_TIMED_OUT,
    REASON_UNREACHABLE,
    AssistantUnavailable,
    BedrockClient,
    tool_name,
)
from odoo.addons.sol_assistant.services.gates import verify
from odoo.addons.sol_assistant.services.guide import selection as guide_selection
from odoo.addons.sol_assistant.services.guide.index import categories
from odoo.addons.sol_assistant.services.guide.prompt import system_blocks
from odoo.addons.sol_assistant.services.instructions import turn_context
from odoo.addons.sol_assistant.services.language import ENGLISH, VIETNAMESE, language_of, latest_language, spoken_in
from odoo.addons.sol_assistant.services.operations import declared_name, declared_operations, offered_operations
from odoo.addons.sol_assistant.services.parts import amounts, known, resolve, shape, signing, understand
from odoo.addons.sol_assistant.services.questions import asked, question_of
from odoo.addons.sol_assistant.services.records import chips, kept_records
from odoo.addons.sol_assistant.services.turn import events, stages
from odoo.addons.sol_assistant.services.turn.dispatch import CallScope, dispatch, refused
from odoo.addons.sol_assistant.services.turn.history import History
from odoo.addons.sol_assistant.services.turn.intake import (
    LimitReached,
    Phone,
    SentAgain,
    TurnRefused,
    checked_documents,
    checked_images,
    checked_references,
    checked_text,
    keep_message,
    named_ids,
)
from odoo.addons.sol_assistant.services.turn.stream import NO_USAGE, stream_round
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_DEVICE
from odoo.addons.sol_laboratory.services.record_id import persisted_id

_logger = logging.getLogger(__name__)

# The reasons Bedrock did not answer after which the turn asks it once more.
RETRIED = (REASON_BUSY, REASON_TIMED_OUT)

# How much of the model's text is logged when nothing of it could be shown.
RAW_LOGGED = 2000

# The events that show the person something besides a text: a turn that shows none of them and no text is blank.
SHOWING = {"action", "sign", "question", "guide", "records", "error"}

# MediLab's note for the one call of the model after an answer of which nothing could be shown.
NOTHING_NOTE = (
    "This note is from MediLab, not from the person. Nothing of your last answer could be shown to the person: a "
    "question written in the text is left out, and so is text that breaks a rule. Answer the person's request now: "
    "call the operations it needs, ask what you need to know with question_ask, or say in plain sentences what you "
    "found or could not do."
)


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


def line_labels(env, action):
    """What a plan's line does while it runs and once it is done, in the person's language."""
    operation = declared_operations().get(action.operation)
    return operation.labels_in(env) if operation else (action.operation, action.operation)


def plan_step_state(state):
    """The step of a plan's line once Do it settled it: made, not made, or not attempted."""
    if state == ACTION_DONE:
        return events.STEP_DONE
    if state in (ACTION_CANCELLED, ACTION_SKIPPED):
        return events.STEP_SKIPPED
    return events.STEP_FAILED


def in_plan(answer):
    """Whether a call's answer is a change that goes on a plan's card: one proposed, not one made at once, refused
    or to sign."""
    action = answer.get("action")
    return bool(action) and action["state"] in ACTION_OPEN_STATES and not events.is_signing(action)


def marked(steps):
    """The events of a generator, each worked out inside `assistant_turn()`; the mark is off while an event is sent."""
    while True:
        with signing.assistant_turn():
            try:
                event = next(steps)
            except StopIteration:
                return
        yield event


class Turn:
    """One message of the person and the assistant's answer to it, or the change they made with Do it and the
    assistant going on after it."""

    def __init__(
        self,
        registry,
        uid,
        context,
        conversation_id,
        text,
        images=(),
        client=None,
        action_id=None,
        references=(),
        acknowledged=(),
        chosen=None,
        documents=(),
        phone: Phone | None = None,
    ):
        self.registry = registry
        self.uid = uid
        self.context = dict(context)
        self.conversation_id = conversation_id
        self.text = text
        # The images added to the message, as (file name, content) pairs.
        self.images = list(images)
        # The documents added to the message to attach to a record, as (file name, content) pairs.
        self.documents = list(documents)
        # The records the message names, as model and id, such as the suggestion the person chose.
        self.references = list(references)
        # The records the message names, checked, with those a typed answer to the open question chose.
        self.named = []
        # The question the message answers, which the model may not ask again in this turn.
        self.answered = None
        # The event of a typed message read as the answer to the open question.
        self.answered_event = None
        self.client = client
        # The action the person made with Do it, which the turn makes and then goes on after.
        self.action_id = action_id
        # The positions of the warnings of its summary the person ticked before Do it.
        self.acknowledged = list(acknowledged)
        # The ids of the plan card's changes the person kept ticked before Do it; None for all of them.
        self.chosen = None if chosen is None else list(chosen)
        # Where the turn was asked, the web or the phone, which its actions keep as their origin.
        self.origin = ORIGIN_PHONE if phone else ORIGIN_WEB
        # The phone the message was sent from with its Idempotency-Key, kept on the message so that a send of it again
        # runs no second turn.
        self.phone = phone
        # What the model's texts are checked against.
        self.facts = verify.Facts(request=text or "")
        # How many other areas the turn was given, at most AREAS_PER_TURN.
        self.areas_given = 0
        # Whether the turn read the guide or found a help topic already, which it does once.
        self.looked_up = False
        # The answer written again after the reply check that calls operations, which the turn goes on with.
        self.recalled = None
        # Whether the turn showed a change's card, which is the person's next step.
        self.proposed = False
        # The model of each stage, and the client the stages besides Act send through; None when the turn was given
        # its client, and then only Act is called.
        self.models = None
        self.sender = None
        # What Understand read of the message, the question Resolve asks first with the name, code or figure it asks
        # about and the reading each answer chooses, and the working notes the Act model is given in the system part, which are never kept.
        self.understanding = None
        self.resolved_question = None
        self.resolved_about = ""
        self.resolved_readings = {}
        # The records Resolve found, kept with its question so the answer's turn knows them.
        self.resolved_found = []
        self.notes = []
        # MediLab's notes for the calls of the model of the turn's last rounds only, such as after a blank answer.
        self.extra_notes = []
        # Whether the turn showed the person anything, the rounds it used and what the model last answered as it was
        # written, which is logged when nothing of it could be shown.
        self.shown = False
        self.rounds_used = 0
        # The daily limit a round of the turn crossed, as limits.reached() gives it.
        self.limit_reached = None
        self.raw = {}
        self.deadline = time.monotonic() + TURN_SECONDS
        # Whether the person stopped the turn, and when it last read whether they did.
        self.stopped_by_person = False
        self.stop_read_at = 0.0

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
        """Make the action with Do it, once, and yield its events; whether the turn goes on. A single action is made
        in one transaction; a plan's actions each in their own, in order. When this call made it, the person's message
        that goes on with the turn and the start of the reply follow its card. An action already made, or one shown
        again because its change differs now, does not go on."""
        with self.environment() as env:
            conversation = self.conversation(env)
            found = env[MODEL_ASSISTANT_ACTION].search(
                [("id", "=", self.action_id), ("conversation_id", "=", conversation.id), ("user_id", "=", env.uid)],
                limit=1,
            )
            if not found:
                raise TurnRefused(env._("This change was not found."))
            first = None
            started = []
            try:
                lead = actions.locked(env, (found.plan_id or found).id)
                made = lead.state in ACTION_OPEN_STATES
                plan = actions.plan_of(lead)
                lines = [(member.id, line_labels(env, member)) for member in plan]
                after = actions.dependencies(plan)
                if made and len(lines) < 2:
                    lead = actions.run(env, lead.id, check_summary=True, acknowledged=self.acknowledged)
                elif made:
                    first = actions.open_plan(env, lead.id, self.chosen, self.acknowledged).state
            except REFUSALS as refusal:
                raise TurnRefused(actions.shown_refusal(env, refusal)) from refusal
            card = events.action(actions.action_values(env, lead))
            going_on = made and lead.state not in ACTION_OPEN_STATES
            if going_on and len(lines) < 2:
                started = self.went_on(env, conversation, lead.id)
        if not made or len(lines) < 2:
            yield card
            if going_on:
                yield from started
            return going_on
        yield from self.run_plan(lead.id, lines, after, first)
        with self.environment() as env:
            card = events.action(actions.action_values(env, actions.stored(env).browse(lead.id)))
            started = self.went_on(env, self.conversation(env), lead.id)
        yield card
        yield from started
        return True

    def went_on(self, env, conversation, action_id):
        """Keep the person's message that goes on after Do it; its event and the start of the reply."""
        conversation.last_used_at = fields.Datetime.now()
        message = self.messages(env).create(
            {"conversation_id": conversation.id, "role": ROLE_PERSON, "action_id": action_id}
        )
        at = fields.Datetime.to_string(message.create_date)
        return [events.person(message.id, "", [], at, action_id), events.reply(f"reply-{message.id}", at)]

    def run_plan(self, lead_id, lines, after, first):
        """Make a plan's changes in order, each in a transaction of its own, with a step on its card's line as it runs
        and once it is made or not. A change one of whose changes `after` names was not made is not attempted; every
        other one is. The first line, in state `first`, and the changes left out or differing now were settled in the
        transaction that found the plan open, so a second Do it finds it made or being made; the ticks the person
        gave are the first line's."""
        states = {lines[0][0]: first}
        for index, (action_id, labels) in enumerate(lines):
            if index:
                with self.environment() as env:
                    states[action_id] = actions.stored(env).browse(action_id).state
            state = states[action_id]
            if state in ACTION_OPEN_STATES and any(
                states[lines[earlier][0]] != ACTION_DONE for earlier in after[index]
            ):
                with self.environment() as env:
                    state = states[action_id] = actions.skip(env, action_id).state
            if state in ACTION_OPEN_STATES:
                yield events.plan_step(lead_id, index, labels, events.STEP_RUNNING)
                with self.environment() as env:
                    try:
                        state = states[action_id] = actions.run_line(env, action_id).state
                    except REFUSALS as refusal:
                        raise TurnRefused(actions.shown_refusal(env, refusal)) from refusal
            elif index == 0 and state not in (ACTION_CANCELLED, ACTION_SKIPPED):
                yield events.plan_step(lead_id, index, labels, events.STEP_RUNNING)
            yield events.plan_step(lead_id, index, labels, plan_step_state(state))

    def start(self):
        """Check the message and the limits and keep the message, before anything is sent; then have Understand read
        it, outside any transaction, and read the conversation as the model is given it. A turn that goes on after Do
        it has its message kept already."""
        reading = self.intake()
        if reading:
            self.understanding = stages.understood(self.sender, self.models, *reading, self.deadline)
        self.prepare()

    def intake(self):
        """Check and keep the message; what Understand is given of it, or None when its call is skipped."""
        reading = None
        with self.environment() as env:
            conversation = self.conversation(env)
            if self.action_id is None:
                text = checked_text(env, self.text)
                if not text and not self.images and not self.documents:
                    raise TurnRefused(env._("Write a message first."))
                images = checked_images(env, self.images)
                documents = checked_documents(env, self.documents)
                open_answer = asking(self.messages(env).search([("conversation_id", "=", conversation.id)]))
                self.answered = question_of(open_answer) if open_answer else None
                references = self.named = checked_references(env, self.references, self.answered) or checked_references(
                    env, typed_references(env, self.answered, text), self.answered
                )
                if open_answer and self.answered and text and not self.references:
                    self.answered_event = events.answered(open_answer["id"], chips(env, kept_records(env, references)))
            self.limits = limits.daily_limits(env)
            if reached := limits.reached(env, self.limits):
                raise LimitReached(reached)
            self.connect(env)
            if self.action_id is None:
                self.keep_sent(env, conversation, text, images, references, documents)
                reading = self.to_understand(env, text, images)
        return reading

    def connect(self, env):
        """Open the client of the model, unless the turn was given one."""
        if self.client is None:
            if not BedrockClient.configured():
                raise AssistantUnavailable(REASON_NOT_SET_UP)
            self.models = stages.models(env)
            self.client = self.sender = BedrockClient(self.models.act)

    def keep_sent(self, env, conversation, text, images, references, documents):
        """Keep the person's message, once per Idempotency-Key of a phone."""
        device = env[MODEL_LABORATORY_DEVICE].browse(self.phone.device_id) if self.phone else None
        key = self.phone.idempotency_key if self.phone else None
        try:
            keep_message(self.messages(env), conversation, text, images, references, documents, device, key)
        except ConcurrencyError as error:
            # Another request with the same key kept the message meanwhile and answers it.
            raise SentAgain from error

    def to_understand(self, env, text, images):
        """The message, the areas the person may use and the context, as Understand is given them; None for a click
        or a typed answer to the open question, and when the turn was given its client."""
        if self.sender is None or understand.skip(text, self.answered, bool(self.answered and self.references)):
            return None
        index = categories()
        candidates = [
            {"id": category, "description": index[category]["description"]}
            for category in guide_selection.candidates(env)
        ]
        context = {
            "open_record_type": self.named[0]["model"] if self.named else None,
            "profiles": guide_selection.person_profiles(env),
            "images": len(images),
            "language": language_of(text),
        }
        return text, candidates, context

    def prepare(self):
        """Read the conversation as the model is given it, with the areas of the guide it needs and what Resolve
        found of the message's names, codes and dates."""
        with self.environment() as env:
            conversation = self.conversation(env)
            self.title = conversation.title
            stored = self.messages(env).search([("conversation_id", "=", conversation.id)])
            answers = [answer for message in stored for answer in message._answer_list()]
            recent = [
                answer.get("operation") for message in stored[-RECENT_MESSAGES:] for answer in message._answer_list()
            ]
            # The Do it that goes on, and an answer to the open question, keep the areas of the turn that led to them.
            going_on = self.action_id is not None or (
                self.answered is not None and (self.understanding is None or self.understanding.kind == "answer")
            )
            self.guide = guide_selection.select(
                env,
                conversation.guide_categories,
                [reference["model"] for reference in self.named],
                recent,
                "" if going_on else self.text,
                None if going_on or self.understanding is None else self.understanding.categories,
            )
            # A message too short to tell, or the Do it that goes on, is in the language of the person's earlier ones.
            self.facts.language = latest_language(message.text for message in stored if message.role == ROLE_PERSON)
            self.facts.interface_language = VIETNAMESE if (env.lang or "").startswith(VIETNAMESE) else ENGLISH
            self.facts.administrator = PROFILE_ADMINISTRATOR in self.guide.profiles
            self.load(env, conversation)
            now = actions.current(env, answers)
            context = turn_context(env, conversation.mode, self.facts.language)
            self.facts.learn(context)
            self.history = History(stored, context, now)
            self.scope = CallScope(persisted_id(conversation), conversation.mode or MODE_READ_ONLY, origin=self.origin)
            for answer in answers:
                self.scope.learn(actions.answer_now(answer, now))
            self.scope.known_ids |= named_ids(env, stored)
            for message in self.history.messages:
                for block in message["content"]:
                    self.facts.learn(block.get("text") or json.dumps(block.get("answer"), ensure_ascii=False))
            self.resolve(env, stored, answers)

    def resolve(self, env, stored, answers):
        """What the message's names, codes and dates stand for, as working notes for the Act model, and the question
        to ask first when one is not clear: never again about a name or code MediLab asked about before, and never
        about a name the assistant's replies and the records they read already carry. The message's amounts and
        quantities are read by code; one that reads two ways is asked about, after any unclear name or code, and the
        answer that chooses a reading gives it."""
        if self.understanding is None:
            return
        answered = self.answered or {}
        readings = answered.get("readings") or {}
        if (typed := (self.text or "").strip()) in readings:
            figures = [{"text": answered["about"], "currency": "", "value": readings[typed]}]
        else:
            figures = amounts.figures(self.text, self.facts.language == VIETNAMESE)
        dates = resolve.dates(env, [found["text"] for found in self.understanding.dates], message=self.text)
        asked_about = [
            answer["data"]["question"].get("about", "")
            for answer in answers
            if answer.get("id") == resolve.QUESTION_ID and isinstance((answer.get("data") or {}).get("question"), dict)
        ]
        shown = stored.filtered(lambda message: message.role != ROLE_PERSON)
        seen = " ".join(
            [message.text or "" for message in shown]
            + [json.dumps(message.answers, ensure_ascii=False) for message in shown if message.answers]
        )
        resolution = resolve.records(
            env,
            self.understanding,
            self.named,
            [text for text in asked_about if text],
            seen,
            known.groups(env, stored),
            self.text or "",
        )
        self.resolved_question = resolve.question(env, resolution)
        self.resolved_about = resolution.unclear()
        self.resolved_found = [
            {key: found[key] for key in ("model", "id", "type", "code", "name")} for found in resolution.found
        ]
        unclear = next((figure for figure in figures if "readings" in figure), None)
        if self.resolved_question is None and unclear:
            asked, self.resolved_readings = amounts.question(env, unclear)
            self.resolved_question = events.question(resolve.QUESTION_ID, asked, [])
            self.resolved_about = unclear["text"]
        self.facts.answered(json.dumps(resolution.found, ensure_ascii=False))
        if notes := resolve.facts_for_model(resolution, dates, figures):
            self.notes.append(notes)
            self.facts.learn(notes)

    def ask_first(self, found):
        """Ask the question Resolve found, as the answer of a question of its own, before the model is called: the
        turn ends with it, and the person's next message answers it."""
        offered = [{"model": chip["model"], "id": chip["id"]} for chip in found["records"]]
        question = {
            "kind": found["kind"],
            "text": found["text"],
            "records": [{"model": record["model"], "suggested_id": record["id"]} for record in offered],
            "options": found["options"],
            "value": found["value"],
            "placeholder": found["placeholder"],
            "about": self.resolved_about,
        }
        if self.resolved_readings:
            question["readings"] = self.resolved_readings
        if found.get("multiple"):
            question["multiple"] = True
            question["chosen"] = [
                {"model": record["model"], "suggested_id": record["id"]} for record in found["chosen"]
            ]
        data = {"question": question, **({"found": self.resolved_found} if self.resolved_found else {})}
        return self.medilab_asks(resolve.QUESTION_ID, data, offered, found["records"])

    def medilab_asks(self, call_id, data, offered=(), shown=()):
        """Ask the person a question MediLab found, as the answer of a question call of its own, kept with the turn:
        the turn ends with it, and the person's next message answers it."""
        call = {"id": call_id, "operation": QUESTION_ASK, "arguments": {}}
        answer = {"id": call_id, "operation": QUESTION_ASK, "data": data, "records": list(offered)}
        self.keep({"role": ROLE_ASSISTANT, "text": "", "calls": [call]})
        self.keep({"role": ROLE_OPERATION, "answers": [answer]})
        labels = self.labels.get(QUESTION_ASK, (QUESTION_ASK, QUESTION_ASK))
        return events.call_answered(self.offered.get(QUESTION_ASK), call, labels, answer, list(shown))

    def load(self, env, conversation):
        """Give the turn the guide and the operations of the conversation's areas, and keep the areas."""
        if self.guide.categories != (conversation.guide_categories or []):
            conversation.guide_categories = list(self.guide.categories)
        self.guide.log()
        self.system = system_blocks(env, self.guide)
        self.offered = offered_operations(env, conversation.mode, self.guide.categories)
        self.labels = {name: operation.labels_in(env) for name, operation in declared_operations().items()}
        self.unknown_labels = (env._("Looking something up"), env._("Looked something up"))
        self.facts.operations = {name for operation in self.offered for name in (operation, tool_name(operation))}

    def give(self, area):
        """Give the turn the operations and the guide of another area, from its next call of the model on."""
        self.areas_given += 1
        with self.environment() as env:
            self.guide.add(area, guide_selection.WHY_ASKED)
            self.load(env, self.conversation(env))

    def reach(self, call):
        """Open the area of an operation the model called that the turn was not given, so the call runs, when the
        person works in that area and the turn may open another; why it cannot run otherwise, or None."""
        name = call["operation"]
        operation = declared_operations().get(name)
        if name in self.offered or operation is None:
            return None
        with self.environment(commit=False) as env:
            if self.scope.mode == MODE_READ_ONLY and operation.changes:
                return env._("This conversation is in Read only, so nothing is changed.")
            if not operation.available_in(env) or operation.category not in guide_selection.candidates(env):
                return env._("This is in an area the person does not work in, or it is not installed.")
            if self.areas_given >= AREAS_PER_TURN:
                return env._("No more areas can be opened in this turn: go on with what you have.")
        _logger.info(
            "The model called %s, of the area %s it was not given: the area is opened", name, operation.category
        )
        self.give(operation.category)
        return None

    def left(self):
        """The seconds the turn has left; none once the person stopped it."""
        if self.stopped() or self.stopped_by_person:
            return 0
        return self.deadline - time.monotonic()

    def clear_stop(self):
        """Forget a stop the person asked before this turn."""
        with self.environment() as env:
            # sudo: the field is the turn's; the conversation is found as the person's own.
            self.conversation(env).sudo().stop_requested = False

    def stopped(self):
        """Whether the person stopped the turn, read at most once every STOP_READ_SECONDS."""
        now = time.monotonic()
        if self.stopped_by_person or now - self.stop_read_at < STOP_READ_SECONDS:
            return self.stopped_by_person
        self.stop_read_at = now
        with self.environment(commit=False) as env:
            # sudo: the conversation was found as the person's own when the turn started.
            conversation = env[MODEL_ASSISTANT_CONVERSATION].sudo().browse(self.conversation_id).exists()
            self.stopped_by_person = bool(conversation.stop_requested)
        return self.stopped_by_person

    def run(self) -> Iterator[dict]:
        """The turn's events, each worked out inside `assistant_turn()`, so that nothing signs while the turn runs."""
        return marked(self.stream())

    def stream(self) -> Iterator[dict]:
        """The turn's events: its title, the answer's text as it is written, the operations it runs, an error, and its
        end. A turn after Do it starts with the action's card, and goes on only when it made the action."""
        try:
            self.clear_stop()
        except TurnRefused as refused:
            yield events.error(str(refused))
            return
        if self.action_id is not None:
            try:
                going_on = yield from self.decide()
            except TurnRefused as refused:
                yield events.error(str(refused))
                return
            if not going_on:
                return
            self.facts.changed = True
            self.shown = True
        try:
            self.start()
        except LimitReached as reached:
            yield events.limit(reached.event)
            with self.environment(commit=False) as env:
                yield events.done(limits.usage(env, self.limits))
            return
        except TurnRefused as refused:
            yield events.error(str(refused))
            return
        except AssistantUnavailable as error:
            with self.environment(commit=False) as env:
                yield events.error(unavailable_message(env, error))
            return
        if self.answered_event:
            yield self.answered_event
        yield events.title(self.title)
        if found := self.resolved_question:
            yield from self.ask_first(found)
            with self.environment(commit=False) as env:
                yield events.done(limits.usage(env, self.limits))
            return
        try:
            stopped = yield from self.watched(self.rounds(TURN_ROUNDS))
            if not stopped and not self.shown and not self.limit_reached and self.left() > 1:
                _logger.warning("The assistant's answer showed nothing, asking once more: %s", self.raw)
                self.extra_notes = [NOTHING_NOTE]
                stopped = yield from self.watched(self.rounds(max(1, TURN_ROUNDS - self.rounds_used)))
                self.extra_notes = []
        except AssistantUnavailable as error:
            with self.environment(commit=False) as env:
                _logger.info("The assistant was unavailable: %s", error)
                yield events.error(unavailable_message(env, error))
            return
        if reached := self.limit_reached or self.reached():
            self.keep({"role": ROLE_ASSISTANT, "text": reached["message"]})
            yield events.text(f"\n\n{reached['message']}" if self.shown else reached["message"])
            yield events.limit(reached)
        elif stopped or not self.shown:
            with self.environment(commit=False) as env:
                env = spoken_in(env, self.facts.language)
                if self.stopped_by_person:
                    note = env._("Stopped.")
                elif stopped:
                    note = env._("I stopped here, because the answer took too long. Ask me to go on.")
                else:
                    _logger.warning("The assistant's answer showed nothing again: %s", self.raw)
                    note = env._("I couldn't work that out. Tell me again in other words.")
            self.keep({"role": ROLE_ASSISTANT, "text": note})
            yield events.text(f"\n\n{note}" if self.shown else note)
        with self.environment(commit=False) as env:
            yield events.done(limits.usage(env, self.limits))

    def rounds(self, count):
        """At most `count` calls of the model, each with the operations it calls run; whether the turn stopped before
        its answer was done, because its time ran out or it used every round."""
        for _round in range(count):
            if self.left() <= 0:
                return True
            self.rounds_used += 1
            answered = yield from self.ask()
            if answered.stop is None:
                return True
            if not answered.calls_operations:
                return False
            # A turn that asks the person a question ends with it.
            if (yield from self.call(answered.calls)):
                return False
            # A turn that crossed a daily limit ends after the round it crossed it in, keeping what it did.
            self.limit_reached = self.reached()
            if self.limit_reached:
                return False
        return True

    def watched(self, steps):
        """The events of `steps`, noting whether one shows the person something: a text, a card, a question, a
        document to sign, the records, the guide's card or an error; a card withdrawn where it is shows nothing new.
        Its value is the value of `steps`."""
        while True:
            try:
                event = next(steps)
            except StopIteration as end:
                return end.value
            if (event["type"] in SHOWING and not event.get("decided")) or (
                event["type"] == "text" and event["text"].strip()
            ):
                self.shown = True
            yield event

    def reached(self):
        """The daily limit the person or the laboratory is past, as limits.reached() gives it in the language of the
        person's messages, or None."""
        with self.environment(commit=False) as env:
            return limits.reached(spoken_in(env, self.facts.language), self.limits)

    def answer(self, messages, notes=()):
        """One call of the model, asked once more when Bedrock was busy or took too long: nothing of it was shown.
        The turn's working notes and `notes`, MediLab's notes for this call only, are given in the system part and
        never kept."""
        system = [*self.system, *({"text": note} for note in (*self.notes, *notes))]
        try:
            return (yield from self.answer_once(system, messages))
        except AssistantUnavailable as error:
            if error.reason not in RETRIED or self.left() <= RETRY_PAUSE_SECONDS + 1:
                raise
            _logger.info("Bedrock did not answer (%s), asking it once more", error.reason)
            time.sleep(RETRY_PAUSE_SECONDS)
        return (yield from self.answer_once(system, messages))

    def answer_once(self, system, messages):
        """One call of the model within the turn's time left."""
        timeout = max(1, min(CALL_SECONDS, int(self.left())))
        started = time.monotonic()
        answered = yield from stream_round(
            self.client, system, messages, list(self.offered.values()), timeout, lambda: self.left() <= 0
        )
        stages.log_call(stages.STAGE_ACT, getattr(self.client, "model", ""), answered.usage, started)
        return answered

    def help_answer(self, called):
        """Whether a text answers how MediLab works: the turn called only the guide and help and made no change, as
        one that goes on after Do it did, and its message names no record and does not answer which record a name or
        code is."""
        chose = bool(self.answered and self.answered.get("about"))
        named = bool(self.understanding and (self.understanding.names or self.understanding.codes))
        return not self.facts.changed and called <= HELP_OPERATIONS and not chose and not named

    def shape_facts(self, text, called):
        """What the reply's shape is held to: the person's request and language, and what the turn shows beside
        the text, with the operations of the round that wrote it."""
        called = self.facts.called | set(called)
        lines = [line for line in shape.lines_of(text) if line.body.strip()]
        return shape.Facts(
            language=self.facts.language,
            interface_language=self.facts.interface_language,
            asked_detail=self.facts.asked_detail,
            asked_steps=self.facts.asked_steps,
            asked_change=self.facts.asked_change,
            help_answer=self.help_answer(called),
            has_guide_block=GUIDE_WHERE in called,
            has_question_block=QUESTION_ASK in called,
            has_next_step=self.proposed or bool(lines and lines[-1].item),
            has_change=bool(self.proposed or self.facts.changed),
            administrator=self.facts.administrator,
        )

    def reply_checked(self, text, called, attempt):
        """The text without the sentences that break a rule of the reply check, with the shape's safe repairs made,
        and the faults left for the model; each fault is logged with its rule, never the text."""
        broken, kept = verify.checked(text, self.facts)
        facts = self.shape_facts(kept, called)
        repaired = shape.repair(kept, shape.check(kept, facts))
        failures = [
            *shape.check(repaired, facts),
            *(shape.Failure(rule, "", verify.RULE_NOTES[rule]) for rule in broken if rule not in verify.DROPPED),
        ]
        rules = sorted({*broken, *(failure.rule for failure in failures)})
        if rules:
            verify.log_failure(rules, attempt)
        return repaired, failures, facts

    def checked(self, text, called):
        """The text the person is shown, and the tokens a second call used. The sentences that break a rule of the
        reply check are left out and the shape's safe repairs made; a text with faults left is written again once,
        when the round called nothing, with MediLab's note in the system part. The failed text and the note are not
        kept. When the answer written again calls operations, such as guide_where instead of saying it cannot, the turn
        goes on with it."""
        repaired, failures, facts = self.reply_checked(text, called, 1)
        if not failures or called or self.left() <= 1:
            return repaired, NO_USAGE
        again = yield from self.answer(self.history.for_call(), [shape.note_for_model(failures, facts)])
        rewritten = "".join(again.text)
        self.raw["rewritten"] = rewritten[:RAW_LOGGED]
        repaired_again, _failures, _facts = self.reply_checked(
            rewritten, [call["operation"] for call in again.calls], 2
        )
        if again.calls and again.stop is not None:
            again.calls = [{**call, "operation": declared_name(call["operation"])} for call in again.calls]
            self.recalled = again
            return repaired_again, again.usage
        shown = repaired_again if rewritten.strip() else repaired
        if not shown:
            # A question written in the text twice is shown as it is, rather than nothing.
            shown = verify.checked(rewritten or text, self.facts, kept_rules=[verify.RULE_QUESTION])[1]
        return shown, again.usage

    def reviewed(self, text, calls):
        """A help answer without the sentences the reviewer finds no source for, among the guide the turn was given
        and the answers of the conversation; any other text as it is."""
        if not text or self.sender is None or calls or not self.help_answer(self.facts.called):
            return text
        failed = stages.unsupported(
            self.sender, self.models, text, stages.sources(self.guide, self.history), self.deadline
        )
        if not failed:
            return text
        _logger.info("Assistant review left out %s sentences no source supports", len(failed))
        if kept := stages.left_out(text, failed):
            return kept
        with self.environment(commit=False) as env:
            return spoken_in(env, self.facts.language)._("I couldn't find this in MediLab's guide.")

    def ask(self):
        """One call of the model; shows its text once it is checked, keeps its message and counts the tokens it used.
        Calls it made after the turn's time ran out are not kept, as they do not run. The text beside a change's call
        is shown, as the answer to what else the person asked: the reply check leaves out a sentence that says the
        change was made."""
        answered = yield from self.answer(self.history.for_call(), self.extra_notes)
        answered.calls = [{**call, "operation": declared_name(call["operation"])} for call in answered.calls]
        calls = answered.calls if answered.stop is not None else []
        text = "".join(answered.text)
        self.raw = {"text": text[:RAW_LOGGED], "calls": [call["operation"] for call in answered.calls]}
        usage = answered.usage
        if calls and {call["operation"] for call in calls} <= HELP_OPERATIONS and verify.answers_already(text):
            _logger.info("The model answered from the guide and looked it up too: the look-up is not run")
            calls = answered.calls = []
        if text:
            text, again = yield from self.checked(text, [call["operation"] for call in calls])
            usage = {key: usage[key] + again[key] for key in usage}
            if self.recalled is not None:
                answered, self.recalled = self.recalled, None
                calls = answered.calls
            text = self.reviewed(text, calls)
            if text:
                yield events.text(text)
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
        question. The changes of a round of two or more changes are one plan: one card, which Do it makes in order; a
        round's changes past PLAN_LINES are refused, for the model to call once the person made the others."""
        answers = []
        planned = sum(
            1 for call in calls if call["operation"] in self.offered and self.offered[call["operation"]].changes
        )
        held = []
        changes = 0
        for call in calls:
            unreached = self.reach(call)
            operation = self.offered.get(call["operation"])
            labels = self.labels.get(call["operation"], self.unknown_labels)
            declared = declared_operations().get(declared_name(call["operation"]))
            changes += bool(declared and declared.changes)
            yield from events.call_started(operation, call, labels)
            if unreached:
                answer = refused(call, unreached)
            elif declared and declared.changes and changes > PLAN_LINES:
                answer = refused(
                    call,
                    f"At most {PLAN_LINES} changes are called at once, and this one was not. Once the person made "
                    "the others, call the rest.",
                )
            elif call["operation"] == TOOLS_MORE and self.areas_given >= AREAS_PER_TURN:
                with self.environment(commit=False) as env:
                    answer = refused(call, env._("No more areas can be opened in this turn: go on with what you have."))
            elif call["operation"] in LOOKUPS and self.looked_up:
                with self.environment(commit=False) as env:
                    answer = refused(call, env._("You looked this up in this turn already: answer from what you have."))
            else:
                answer = dispatch(self.environment, self.offered, call, self.scope)
                # The cards of earlier turns this change replaces show withdrawn where they are.
                for card in answer.pop("withdrawn", []):
                    yield events.withdrawn(card)
            if call["operation"] == TOOLS_MORE and "data" in answer:
                self.give(answer["data"]["area"])
            self.looked_up |= call["operation"] in LOOKUPS and any((answer.get("data") or {}).values())
            if self.named:
                with self.environment(commit=False) as env:
                    answer = settled(env, answer, self.named)
            answer = repeated(answer, self.answered)
            self.scope.learn(answer)
            self.facts.called.add(call["operation"])
            self.facts.answered(json.dumps(answer, ensure_ascii=False))
            self.facts.changed |= answer.get("action", {}).get("state") == ACTION_DONE
            self.proposed |= answer.get("action", {}).get("state") in ACTION_OPEN_STATES
            answers.append(answer)
            shown = []
            if answer.get("records"):
                with self.environment(commit=False) as env:
                    shown = chips(env, kept_records(env, answer["records"]))
                self.facts.answered(json.dumps(shown, ensure_ascii=False))
            if planned > 1 and in_plan(answer):
                held.append(answer["action"]["id"])
                continue
            yield from events.call_answered(operation, call, labels, answer, shown)
        self.keep({"role": ROLE_OPERATION, "answers": answers})
        self.history.add(ROLE_OPERATION, [{"answer": answer} for answer in answers])
        if held:
            with self.environment() as env:
                card = actions.action_values(env, actions.linked(env, held))
            yield events.action(card)
        if any(question_of(answer) for answer in answers):
            return True
        # A refusal that a choice of the person settles is asked by MediLab itself, as the model might not ask it.
        if settling := next((answer for answer in answers if answer.get("ask")), None):
            yield from self.medilab_asks(f"{settling['id']}_ask", asked(settling["ask"]))
            return True
        return False
