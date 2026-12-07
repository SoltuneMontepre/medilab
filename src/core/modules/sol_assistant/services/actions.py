"""The actions of the assistant: each call of an operation that changes something, kept before anything runs, then
made at once or on the person's Do it. An action runs once: its row is locked and its state checked first."""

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
    ACTION_WAITING,
    ORIGIN_WEB,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.services.operations import OperationRefused, declared_operations
from odoo.addons.sol_assistant.services.parts import summaries
from odoo.addons.sol_assistant.services.records import chips, documents_of, kept_records
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.approvals import DECISION_SIGNED
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

_logger = logging.getLogger(__name__)

REFUSALS = (OperationRefused, UserError, AccessError, ValidationError)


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
    zone and the records it created or changed as chips."""
    operation = declared_operations().get(action.operation)
    return {
        "id": action.id,
        "operation": action.operation,
        "label": operation.label_in(env) if operation else action.operation,
        "summary": action.summary,
        "acknowledged": action.acknowledged or [],
        "state": action.state,
        "result": localized(env, action.result),
        "confirmation": action.confirmation or "",
        "records": chips(env, kept_records(env, action.documents)),
    }


def propose(env, conversation_id, mode, operation, call, summary):
    """Keep the action of a call before anything runs; a call already kept answers its action, and so does the same
    change still open in the conversation, which is never proposed twice."""
    actions = stored(env)
    found = actions.search([("key", "=", call["id"])], limit=1) or actions.search(
        [
            ("conversation_id", "=", conversation_id),
            ("operation", "=", operation.name),
            ("arguments_hash", "=", arguments_hash(call["arguments"])),
            ("state", "in", list(ACTION_OPEN_STATES)),
        ],
        limit=1,
    )
    if found:
        return found
    return actions.create(
        {
            "conversation_id": conversation_id,
            "user_id": env.uid,
            "operation": operation.name,
            "arguments": call["arguments"],
            "arguments_hash": arguments_hash(call["arguments"]),
            "summary": summary,
            "mode": mode,
            "origin": ORIGIN_WEB,
            "key": call["id"],
        }
    )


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


def made_values(person, operation, arguments, result):
    """What an action keeps once it is made: the records it created or changed, and the system's sentence that says
    so. An operation's confirmation is its text, or a sentence of `confirmations.sentence`, whose records are kept
    with the others so they show as chips."""
    documents = documents_of(operation.records(person, arguments, result) if operation.records else [])
    confirmation = operation.confirmation(person, arguments, result)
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
    if check_summary:
        summary = as_json(operation.summary(person, action.arguments))
        if summary != action.summary:
            action.write({"summary": summary, "acknowledged": [], "state": ACTION_PROPOSED})
            return action
    if isinstance(action.summary, dict) and summaries.unacknowledged(action.summary, action.acknowledged):
        raise UserError(env._("Tick each warning before making this change."))
    try:
        with env.cr.savepoint():
            result = as_json(operation.run(person, action.arguments))
            made = made_values(person, operation, action.arguments, result)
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


def end_signing(env, action_id):
    """The end of the document's signing dialog, as the client reports it: the action is done, with its confirmation
    read back from the document, when the person's signature now stands, and cancelled otherwise. What the client
    says is not trusted: the document is read again."""
    action = locked(env, action_id)
    if action.state != ACTION_SIGNING:
        return action
    step = action.summary or {}
    model = step.get("model")
    document = env[model].browse(step.get("id")).exists() if model in env else None
    operation = declared_operations().get(action.operation)
    if not (operation and hasattr(document, "_approval_open_rows") and signed_since(env, document, action.create_date)):
        action.state = ACTION_CANCELLED
        return action
    person = env(context={**env.context, ACTION_CONTEXT: action.id})
    result = action.result or {}
    action.write({"state": ACTION_DONE, **made_values(person, operation, action.arguments, result)})
    return action


def wait(env, action_id):
    """Keep a proposed action for later."""
    action = locked(env, action_id)
    if action.state == ACTION_PROPOSED:
        action.state = ACTION_WAITING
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
    if action["state"] == ACTION_DONE:
        return {**now, "data": action["result"]}
    if action["state"] in (ACTION_REFUSED, ACTION_FAILED):
        return {**now, "refused": action["result"]["refused"]}
    return {**answer, "action": action}
