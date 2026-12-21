"""The actions of the assistant: each call of an operation that changes something, kept before anything runs, then
made at once or on the person's Do it. An action runs once: its row is locked and its state checked first."""

import contextlib
import hashlib
import json
import logging
import uuid

from psycopg2.errors import LockNotAvailable

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_CANCELLED,
    ACTION_CONTEXT,
    ACTION_DONE,
    ACTION_FAILED,
    ACTION_OPEN_STATES,
    ACTION_PROPOSED,
    ACTION_REFUSED,
    ACTION_SIGNING,
    ACTION_SKIPPED,
    ACTION_WAITING,
    ORIGIN_WEB,
    ROLE_PERSON,
    SUMMARY_SIGN,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION, MODEL_ASSISTANT_MESSAGE
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIERS
from odoo.addons.sol_assistant.services.language import latest_language, spoken_in
from odoo.addons.sol_assistant.services.operations import OperationRefused, declared_operations
from odoo.addons.sol_assistant.services.parts import summaries
from odoo.addons.sol_assistant.services.records import chips, documents_of, kept_records
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.approvals import DECISION_SIGNED
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

_logger = logging.getLogger(__name__)

REFUSALS = (OperationRefused, UserError, AccessError, ValidationError)
# How many of the person's latest messages tell the language the system writes its sentences in.
SPOKEN_MESSAGES = 5


def refusal_text(refusal):
    return str(refusal.args[0] if refusal.args else refusal)


def shown_refusal(env, refusal):
    """A refusal as the person reads it: the system's own message, which the screens show, or plain words in place of
    one written for the model or naming the system's technical names."""
    if isinstance(refusal, OperationRefused):
        return env._("This change could not be made: something it names was not found or has changed. Ask me again.")
    if isinstance(refusal, AccessError):
        return env._("You may not make this change.")
    return refusal_text(refusal)


def refused_result(env, refusal):
    """The result of a refused action: the refusal the model is told, and the message its card shows."""
    return {"refused": refusal_text(refusal), "message": shown_refusal(env, refusal)}


def as_json(value):
    """A value as plain JSON, with dates and other values as text."""
    return json.loads(json.dumps(value, default=str))


def arguments_hash(arguments):
    return hashlib.sha256(json.dumps(arguments, sort_keys=True).encode()).hexdigest()


def stored(env):
    # sudo: a person reads their actions, but only the assistant writes them, after it checked they are theirs.
    return env[MODEL_ASSISTANT_ACTION].sudo()


def action_values(env, action):
    """An action as the panel shows it: its operation named by its label, its result's times in the person's time
    zone and the records it created or changed as chips. A plan's first action is its card, with each action of the
    plan as a line; any other action of a plan names its first, as it is drawn on that card."""
    operation = declared_operations().get(action.operation)
    values = {
        "id": action.id,
        "operation": action.operation,
        "label": operation.label_in(env) if operation else action.operation,
        "running_label": operation.label_in(env) if operation else action.operation,
        "done_label": operation.done_label_in(env) if operation else action.operation,
        "summary": action.summary,
        "acknowledged": action.acknowledged or [],
        "state": action.state,
        "result": localized(env, action.result),
        "confirmation": action.confirmation or "",
        "records": chips(env, kept_records(env, action.documents)),
    }
    if action.plan_id:
        return {**values, "plan": action.plan_id.id}
    plan = plan_of(action)
    if len(plan) < 2:
        return values
    lines = [{**line_values(env, member), "after": sorted(after)} for member, after in zip(plan, dependencies(plan))]
    return {
        **values,
        "label": env._("Making %s changes", len(plan)),
        "running_label": env._("Making %s changes", len(plan)),
        "done_label": env._("Made %s changes", len(plan)),
        "summary": None,
        "tier": max((line["tier"] for line in lines), key=TIERS.index),
        "state": plan_state(plan),
        "confirmation": "\n".join(line["confirmation"] for line in lines if line["confirmation"]),
        "records": [],
        "actions": lines,
    }


def plan_of(action):
    """The actions of the plan whose first action is `action`, in the order they run; the action alone when it leads
    no plan."""
    return action | stored(action.env).search([("plan_id", "=", action.id)], order="plan_index, id")


def tier_of(env, action, operation):
    """The tier an action runs at; confirm when its operation works it out and cannot now."""
    try:
        return operation.tier_for(env, action.arguments)
    except Exception:
        return TIER_CONFIRM


# A plan line's state as its card draws it: pending until Do it, then made, not made, or not attempted.
LINE_STATES = {ACTION_WAITING: ACTION_PROPOSED, ACTION_REFUSED: ACTION_FAILED, ACTION_CANCELLED: ACTION_SKIPPED}
# The states of a plan line whose card says why it was not made.
LINE_MESSAGES = (ACTION_REFUSED, ACTION_FAILED, ACTION_SKIPPED, ACTION_CANCELLED)


def line_values(env, action):
    """One action of a plan as its card's line."""
    operation = declared_operations().get(action.operation)
    labels = operation.labels_in(env) if operation else (action.operation, action.operation)
    return {
        "id": action.id,
        "operation": action.operation,
        "label": labels[0],
        "running_label": labels[0],
        "done_label": labels[1],
        "summary": action.summary,
        "tier": tier_of(env, action, operation) if operation else TIER_CONFIRM,
        "state": LINE_STATES.get(action.state, action.state),
        "confirmation": action.confirmation or "",
        "records": chips(env, kept_records(env, action.documents)),
        "message": (action.result or {}).get("message", "") if action.state in LINE_MESSAGES else "",
    }


def plan_state(plan):
    """The state of a plan's card: open while a change of it is open, done when every change the person kept is made,
    the state of the first that was not made otherwise, and cancelled when none was attempted."""
    states = plan.mapped("state")
    opened = next((state for state in states if state in ACTION_OPEN_STATES), None)
    if opened:
        return opened
    stopped = next((state for state in states if state in (ACTION_REFUSED, ACTION_FAILED)), None)
    if stopped:
        return stopped
    if ACTION_DONE in states:
        return ACTION_DONE
    if all(state in (ACTION_CANCELLED, ACTION_SKIPPED) for state in states):
        return ACTION_CANCELLED
    return plan[:1].state


def named_records(action):
    """The records a plan's change names: each record argument by its kind and value, such as ("task", "5") for
    task_id 5 or for one of task_ids, and the document its summary shows."""
    named = set()
    for key, value in record_arguments(action.arguments).items():
        kind = key.removesuffix("_ids").removesuffix("_id")
        for item in value if isinstance(value, list) else [value]:
            named.add((kind, str(item)))
    document = (action.summary or {}).get("document") if isinstance(action.summary, dict) else None
    if isinstance(document, dict) and document.get("model") and document.get("id"):
        named.add((document["model"], str(document["id"])))
    return named


def dependencies(plan):
    """For each change of a plan, the places of the earlier changes it depends on: those naming a record it names
    too, such as claiming the task a later change starts. A change that names no record of an earlier one is made
    whether or not that one is."""
    named = [named_records(member) for member in plan]
    return [{earlier for earlier in range(index) if named[earlier] & named[index]} for index in range(len(named))]


def linked(env, action_ids):
    """The plan of the actions of one round, in the order the model called them: the first is its card, the others
    are its lines. An action already in another plan stays there."""
    actions = stored(env).browse(list(dict.fromkeys(action_ids))).filtered(lambda action: not action.plan_id)
    lead = actions[:1]
    for index, member in enumerate(actions[1:], start=1):
        if not plan_of(member)[1:]:
            member.write({"plan_id": lead.id, "plan_index": index})
    return lead


def summary_now(env, action):
    """The summary of the action's change as it would be made now; None when its operation no longer exists."""
    operation = declared_operations().get(action.operation)
    if operation is None or operation.summary is None:
        return None
    return as_json(operation.summary(env(context={**env.context, ACTION_CONTEXT: action.id}), action.arguments))


def changed_result(env):
    """The result of a plan's action whose change differs now from the one shown."""
    return {
        "refused": "The record changed since this change was shown.",
        "message": env._("This change differs now from the one shown. Ask me again."),
    }


def left_out_result(env):
    """The result of a plan's change the person did not keep ticked."""
    return {"refused": "The person left this change out.", "message": env._("You left this change out.")}


def skipped_result(env):
    """The result of a plan's change not attempted, because a change it depends on was not made."""
    return {
        "refused": "It was not attempted, because a change of its plan naming the same record was not made.",
        "message": env._("Not attempted: a change it depends on was not made."),
    }


def open_plan(env, lead_id, chosen=None, acknowledged=None):
    """Start a plan with Do it, in the transaction that finds it open, so a second Do it finds it made or being
    made: each open change the person did not keep ticked is cancelled, each other whose change differs now from the
    one shown is refused, and the first change is made when it is kept. `chosen` are the ids of the changes kept, all
    of them when None."""
    lead = locked(env, lead_id)
    plan = plan_of(lead)
    kept = set(plan.ids if chosen is None else chosen) & set(plan.ids)
    if not kept:
        raise UserError(env._("Tick at least one change to make."))
    for member in plan.filtered(lambda member: member.state in ACTION_OPEN_STATES):
        if member.id not in kept:
            member.write({"state": ACTION_CANCELLED, "result": left_out_result(env)})
        elif member != lead and summary_now(env, member) != member.summary:
            member.write({"state": ACTION_REFUSED, "result": changed_result(env)})
    if lead.state not in ACTION_OPEN_STATES:
        return lead
    return run_line(env, lead.id, acknowledged)


def run_line(env, action_id, acknowledged=None):
    """Make one change of a plan: one that cannot be made, whose change differs now from the one shown, or that waits
    for a tick, is refused with the reason. Once it is made, each open change of the plan that depends on it is shown
    as it reads after it, so what it changed is not a difference."""
    try:
        action = run(env, action_id, check_summary=True, acknowledged=acknowledged)
    except REFUSALS as refusal:
        action = stored(env).browse(action_id)
        action.write({"state": ACTION_REFUSED, "result": refused_result(env, refusal)})
        return action
    if action.state in ACTION_OPEN_STATES:
        action.write({"state": ACTION_REFUSED, "result": changed_result(env)})
    elif action.state == ACTION_DONE:
        plan = plan_of(action.plan_id or action)
        place = list(plan).index(action)
        for member, after in zip(plan, dependencies(plan)):
            if place in after and member.state in ACTION_OPEN_STATES:
                # One that cannot be shown now is refused with its reason when it runs.
                with contextlib.suppress(*REFUSALS):
                    member.summary = summary_now(env, member) or member.summary
    return action


def skip(env, action_id):
    """Leave a change of a plan unmade, as a change it depends on was not made."""
    action = locked(env, action_id)
    if action.state in ACTION_OPEN_STATES:
        action.write({"state": ACTION_SKIPPED, "result": skipped_result(env)})
    return action


def record_arguments(arguments):
    """The arguments of a call that name records, such as record_id or sample_ids."""
    return {key: value for key, value in (arguments or {}).items() if key.endswith(("_id", "_ids")) and value}


def asked_at(env, conversation_id):
    """When the person sent the conversation's latest message, which started this turn."""
    latest = env[MODEL_ASSISTANT_MESSAGE].search(
        [("conversation_id", "=", conversation_id), ("role", "=", ROLE_PERSON)], order="id desc", limit=1
    )
    return latest.create_date


def withdraw(env, conversation_id, operation, arguments):
    """Withdraw the open changes of earlier turns that a change of this turn replaces: the same operation with the
    same arguments, or on the same records, such as a sample recorded again after the person corrected it. Each is
    cancelled with the open actions of its plan, as the plan no longer is what the person asked for. Gives the cards
    withdrawn."""
    started = asked_at(env, conversation_id)
    if not started:
        return stored(env)
    records = record_arguments(arguments)
    earlier = stored(env).search(
        [
            ("conversation_id", "=", conversation_id),
            ("operation", "=", operation.name),
            ("state", "in", list(ACTION_OPEN_STATES)),
            ("create_date", "<", started),
        ]
    )
    replaced = earlier.filtered(
        lambda action: (
            action.arguments_hash == arguments_hash(arguments)
            or (records and record_arguments(action.arguments) == records)
        )
    )
    cards = stored(env)
    for action in replaced:
        card = action.plan_id or action
        for member in plan_of(card).filtered(lambda member: member.state in ACTION_OPEN_STATES):
            member.state = ACTION_CANCELLED
        cards |= card
    return cards


def propose(env, conversation_id, mode, operation, call, summary, origin=ORIGIN_WEB):
    """Keep the action of a call before anything runs, with the cards of earlier turns it replaces withdrawn, and
    where it was asked: the web or the phone. A call already kept answers its action, and so does the same change
    proposed earlier in this turn, which is never proposed twice."""
    actions = stored(env)
    found = actions.search([("key", "=", call["id"])], limit=1)
    if found:
        return found, actions
    withdrawn = withdraw(env, conversation_id, operation, call["arguments"])
    found = actions.search(
        [
            ("conversation_id", "=", conversation_id),
            ("operation", "=", operation.name),
            ("arguments_hash", "=", arguments_hash(call["arguments"])),
            ("state", "in", list(ACTION_OPEN_STATES)),
        ],
        limit=1,
    )
    if found:
        return found, withdrawn
    action = actions.create(
        {
            "conversation_id": conversation_id,
            "user_id": env.uid,
            "operation": operation.name,
            "arguments": call["arguments"],
            "arguments_hash": arguments_hash(call["arguments"]),
            "summary": summary,
            "mode": mode,
            "origin": origin,
            "key": call["id"],
        }
    )
    return action, withdrawn


def locked(env, action_id):
    """The person's own action, its row locked until the transaction ends; refused while another request holds it.
    Another person's action, or an id with no action, is not found, whoever may read it."""
    action = stored(env).browse(action_id)
    try:
        env.cr.execute(
            SQL(
                "SELECT id FROM %s WHERE id = %s AND user_id = %s FOR UPDATE NOWAIT",
                SQL.identifier(action._table),
                action.id,
                env.uid,
            )
        )
    except LockNotAvailable as error:
        raise UserError(env._("This change is being made.")) from error
    if not env.cr.fetchone():
        raise UserError(env._("This change was not found."))
    return action


def speaking(person, action):
    """The person's environment in the language their latest messages of the action's conversation are written in,
    for the sentences the system writes them; in their interface's when none tells or it is not installed."""
    texts = (
        person[MODEL_ASSISTANT_MESSAGE]
        .search(
            [("conversation_id", "=", action.conversation_id.id), ("role", "=", ROLE_PERSON), ("text", "!=", False)],
            order="id desc",
            limit=SPOKEN_MESSAGES,
        )
        .mapped("text")
    )
    return spoken_in(person, latest_language(reversed(texts)))


def made_values(person, operation, action, result):
    """What an action keeps once it is made: the records it created or changed, and the system's sentence that says
    so, in the language of the person's messages. An operation's confirmation is its text, or a sentence of
    `confirmations.sentence`, whose records are kept with the others so they show as chips."""
    arguments = action.arguments
    documents = documents_of(operation.records(person, arguments, result) if operation.records else [])
    confirmation = operation.confirmation(speaking(person, action), arguments, result)
    if isinstance(confirmation, dict):
        named = [{"model": chip["model"], "id": chip["id"]} for chip in confirmation["records"]]
        documents += [document for document in named if document not in documents]
        confirmation = confirmation["text"]
    return {"documents": documents, "confirmation": confirmation or ""}


def run(env, action_id, check_summary=False, acknowledged=None):
    """Make the action, once: one that is no longer open is left as it is. With `check_summary`, a change whose
    summary differs from the one shown, such as after someone else changed the record, is shown again instead, its
    ticks cleared. `acknowledged` are the positions of the warnings the person ticked, kept on the action; it is
    refused while a warning that asks for a tick has none."""
    action = locked(env, action_id)
    if action.state not in ACTION_OPEN_STATES:
        return action
    if acknowledged is not None:
        action.acknowledged = list(acknowledged)
    operation = declared_operations().get(action.operation)
    if operation is None:
        action.write(
            {
                "state": ACTION_REFUSED,
                "result": {
                    "refused": env._("This operation no longer exists."),
                    "message": env._("This change can no longer be made."),
                },
            }
        )
        return action
    person = env(context={**env.context, ACTION_CONTEXT: action.id})
    if check_summary and operation.summary is not None:
        summary = as_json(operation.summary(person, action.arguments))
        if summary != action.summary:
            action.write({"summary": summary, "acknowledged": [], "state": ACTION_PROPOSED})
            return action
    if isinstance(action.summary, dict) and summaries.unacknowledged(action.summary, action.acknowledged):
        raise UserError(env._("Tick each warning before making this change."))
    try:
        with env.cr.savepoint():
            result = as_json(operation.run(person, action.arguments))
            made = made_values(person, operation, action, result)
        action.write({"state": ACTION_DONE, "result": result, **made})
    except REFUSALS as refusal:
        action.write({"state": ACTION_REFUSED, "result": refused_result(env, refusal)})
    except Exception:
        error_id = uuid.uuid4().hex[:8]
        _logger.exception("Assistant action %s failed, error %s", action.id, error_id)
        result = {
            "refused": env._("The change failed, error %s.", error_id),
            "message": env._(
                "Something went wrong and the change was not made. If it happens again, give support the code %s.",
                error_id,
            ),
        }
        action.write({"state": ACTION_FAILED, "result": result})
    return action


def keep_signing(env, action, step, data):
    """Keep a sign call's action waiting for the person to sign in the document's own dialog, with what its handler
    read; one whose signature is refused anyway is refused with the step's message."""
    if step["blocked"]:
        action.write({"state": ACTION_REFUSED, "result": {"refused": step["blocked"], "message": step["blocked"]}})
    else:
        action.write({"state": ACTION_SIGNING, "result": data})
    return action


def signed_since(env, document, since):
    """Whether the person's signature on the document, made since then, still stands."""
    person = env[MODEL_PERSON]._current()
    rows = document._approval_open_rows()
    return bool(
        person
        and rows.filtered(
            lambda row: row.signer_id == person and row.decision == DECISION_SIGNED and row.create_date >= since
        )
    )


def replaced_signing(env, action):
    """Whether another signing of the conversation names the action's document and is newer or done, such as the card
    that withdrew it, so a signature counts for that one only."""
    step = action.summary or {}
    others = stored(env).search([("conversation_id", "=", action.conversation_id.id), ("id", "!=", action.id)])
    return any(
        (other.summary or {}).get("kind") == SUMMARY_SIGN
        and (other.summary or {}).get("model") == step.get("model")
        and (other.summary or {}).get("id") == step.get("id")
        and (other.id > action.id or other.state == ACTION_DONE)
        for other in others
    )


def end_signing(env, action_id):
    """The end of the document's signing dialog, as the client reports it: the action is done, with its confirmation
    read back from the document, when the person's signature now stands, and cancelled otherwise. A cancelled signing
    no other signing of its document replaced is read again, so a signature made after its dialog closed, or from the
    document's own screen, still makes it done. What the client says is not trusted: the document is read again."""
    action = locked(env, action_id)
    signing = action.state == ACTION_SIGNING
    cancelled = action.state == ACTION_CANCELLED and (action.summary or {}).get("kind") == SUMMARY_SIGN
    if not (signing or (cancelled and not replaced_signing(env, action))):
        return action
    step = action.summary or {}
    model = step.get("model")
    document = env[model].browse(step.get("id")).exists() if model in env else None
    operation = declared_operations().get(action.operation)
    if not (operation and hasattr(document, "_approval_open_rows") and signed_since(env, document, action.create_date)):
        if signing:
            action.state = ACTION_CANCELLED
        return action
    person = env(context={**env.context, ACTION_CONTEXT: action.id})
    result = action.result or {}
    action.write({"state": ACTION_DONE, **made_values(person, operation, action, result)})
    return action


def wait(env, action_id):
    """Keep a proposed action for later, with every action of the plan it leads."""
    action = locked(env, action_id)
    for member in plan_of(action):
        if member.state == ACTION_PROPOSED:
            member.state = ACTION_WAITING
    return action


def current(env, answers):
    """The actions the answers name, by id, as they are now."""
    ids = [answer["action"]["id"] for answer in answers if "action" in answer]
    return {action.id: action_values(env, action) for action in stored(env).browse(ids).exists()}


def answer_now(answer, actions):
    """An answer with its action as it is now: the model learns of a change the person made or refused since."""
    if "action" not in answer or answer["action"]["id"] not in actions:
        return answer
    action = actions[answer["action"]["id"]]
    now = {"id": answer["id"], "operation": answer["operation"], "action": action}
    state = action["state"]
    if action.get("actions"):
        # A plan's card has the plan's state; its first line is the first action's own, never skipped but cancelled.
        state = action["actions"][0]["state"]
        state = ACTION_CANCELLED if state == ACTION_SKIPPED else state
    result = action["result"] or {}
    if state == ACTION_DONE:
        return {**now, "data": result}
    if state in (ACTION_REFUSED, ACTION_FAILED):
        return {**now, "refused": result.get("refused") or result.get("message", "")}
    if state in (ACTION_SKIPPED, ACTION_CANCELLED) and result.get("refused"):
        return {**now, "refused": result["refused"]}
    if state == ACTION_SKIPPED:
        return {**now, "refused": "It was not attempted, because a change of its plan it depends on was not made."}
    return {**answer, "action": action}
