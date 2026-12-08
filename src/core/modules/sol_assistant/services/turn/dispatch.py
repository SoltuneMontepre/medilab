"""A call of the model run by its operation's tier and the conversation's mode. A read runs in a transaction that is
rolled back, so it writes nothing whatever it does. A change is kept as an action first: it is made at once only in Act,
when it is the person's own work and names only records the conversation has read; otherwise it is shown to the person
to decide."""

import logging
import uuid
from dataclasses import dataclass, field

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_DONE,
    CONVERSATION_CONTEXT,
    MODE_ACT,
    MODE_READ_ONLY,
    SUMMARY_SIGN,
)
from odoo.addons.sol_assistant.constants.operations import TIER_READ, TIER_SIGN, TIER_WRITE
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.actions import REFUSALS, as_json, refusal_text
from odoo.addons.sol_assistant.services.document_reads import READ_MODELS
from odoo.addons.sol_assistant.services.operations import OperationRefused, check_arguments
from odoo.addons.sol_assistant.services.parts import precheck, signing, summaries
from odoo.addons.sol_assistant.services.records import documents_of
from odoo.addons.sol_assistant.services.times import localized

_logger = logging.getLogger(__name__)

# What the model is told of a change shown to the person.
SHOWN_NOTE = (
    "Nothing was changed yet. The change is shown to the person, who makes it with Do it or keeps it for later with "
    "Wait. Never say it was created, changed, assigned or done, and say nothing of it waiting: MediLab shows its state. "
    "Your text after it is not shown; you are told how it went when the person makes it."
)
# What the model is told of a change made at once, which MediLab confirms to the person itself.
CONFIRMED_NOTE = "It was made, and the person was shown that it was. Do not say again that it was made."
# What the model is told of a read given an id of another document type, which read the record linked to it.
RETYPED_NOTE = (
    "{id} is the id of a {other}, not of a {model}: this is the latest {model} of that {other}, whose own id is "
    "{linked}."
)
# What the model is told of a document to sign.
SIGNING_NOTE = (
    "Nothing was signed. The document's own signing dialog is shown to the person, who signs there; you never sign. "
    "Never say it was signed, sent or approved: MediLab shows how it ends."
)


@dataclass
class CallScope:
    """What a call runs within: the conversation, its mode, the ids of the records its answers gave, and the ids
    of the records the conversation gave or named by their model, which tell one document type's id from
    another's."""

    conversation_id: int
    mode: str
    known_ids: set = field(default_factory=set)
    known_records: dict = field(default_factory=dict)

    def learn(self, answer):
        """Remember the ids of the records an answer gave."""
        self.known_ids |= ids_in(answer.get("data"))
        for model, record_id in documents_in([answer.get("records"), answer.get("data")]):
            self.know(model, record_id)

    def know(self, model, record_id):
        """Remember a record the conversation gave or named, by its model."""
        self.known_records.setdefault(model, set()).add(record_id)


def ids_in(value):
    """The ids of the records in an answer's data: every integer under a key named id."""
    found = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "id" and isinstance(item, int):
                found.add(item)
            else:
                found |= ids_in(item)
    elif isinstance(value, list):
        for item in value:
            found |= ids_in(item)
    return found


def documents_in(value):
    """The records in an answer, as (model, id): every object with a model and an integer id."""
    found = set()
    if isinstance(value, dict):
        if isinstance(value.get("model"), str) and isinstance(value.get("id"), int):
            found.add((value["model"], value["id"]))
        for item in value.values():
            found |= documents_in(item)
    elif isinstance(value, list):
        for item in value:
            found |= documents_in(item)
    return found


def retyped(env, scope, operation, arguments):
    """For a read of one record given an id the conversation knows only as another document type's, such as an
    order's id given to the read of a quotation: the latest record of the read's type that links to that record,
    put in the arguments, and the note that tells the model so; a refusal it can act on when none links to it.
    None when the id is one of the read's type or one the conversation does not know."""
    model = READ_MODELS.get(operation.name)
    record_id = arguments.get("record_id")
    if not model or record_id in scope.known_records.get(model, ()):
        return None
    other = next(
        (name for name, ids in scope.known_records.items() if record_id in ids and name != model and name in env),
        None,
    )
    if other is None:
        return None
    records = env[model]
    for name, link in records._fields.items():
        if link.type == "many2one" and link.comodel_name == other and link.store:
            linked = records.search([(name, "=", record_id)], order="id desc", limit=1)
            if linked:
                arguments["record_id"] = linked.id
                return RETYPED_NOTE.format(
                    id=record_id, other=env[other]._description, model=records._description, linked=linked.id
                )
    raise OperationRefused(
        env._(
            "%(id)s is the id of a %(other)s, not of a %(model)s: read it with the operations of its own type, "
            "or find the record you need by its code. Never ask the person for an id.",
            id=record_id,
            other=env[other]._description,
            model=records._description,
        )
    )


def explicit(arguments, scope):
    """Whether every record the arguments name by id is one the conversation has read."""
    named = {value for key, value in arguments.items() if key.endswith("_id") and isinstance(value, int)}
    return named <= scope.known_ids


def refused(call, message, ask=None):
    """The answer of a refused call; with `ask`, the question that settles the refusal, which MediLab asks the person."""
    answer = {"id": call["id"], "operation": call["operation"], "refused": message}
    return {**answer, "ask": ask} if ask else answer


def signing_step_of(env, operation, arguments):
    """What a sign operation's handler reads, and the signing step of the document it names, worked out without
    signing; no step when it names none."""
    data = as_json(operation.run(env, arguments))
    named = data.get("sign") if isinstance(data, dict) else None
    if not named or named.get("model") not in env:
        return data, None
    return data, signing.signing_step(env, env[named["model"]].browse(named["id"]))


def kept_to_sign(environment, scope, operation, call, data, step):
    """The answer of a sign call: its action kept signing with the step as its summary, or refused with what refuses
    the signature anyway."""
    with environment() as env:
        action, withdrawn = actions.propose(
            env, scope.conversation_id, scope.mode, operation, call, {"kind": SUMMARY_SIGN, **step}
        )
        values = actions.action_values(env, actions.keep_signing(env, action, step, data))
        cards = [actions.action_values(env, card) for card in withdrawn]
    answer = {"id": call["id"], "operation": operation.name, "action": values}
    if cards:
        answer["withdrawn"] = cards
    if step["blocked"]:
        answer["refused"] = step["blocked"]
    else:
        answer["data"] = data
        answer["note"] = SIGNING_NOTE
    return answer


def dispatch(environment, offered, call, scope):
    """The answer of a call: the operation's data with the records it is about, its action, or why it was refused.
    `environment` opens the person's environment in a transaction of its own; `offered` are the operations the model
    was given."""
    with environment(commit=False) as env:
        env = env(context={**env.context, CONVERSATION_CONTEXT: scope.conversation_id})
        operation = offered.get(call["operation"])
        if operation is None:
            return refused(call, env._("There is no operation %s.", call["operation"]))
        try:
            check_arguments(env, operation.input_schema, call["arguments"])
            tier = operation.tier_for(env, call["arguments"])
            if tier == TIER_READ:
                note = retyped(env, scope, operation, call["arguments"])
                data = localized(env, as_json(operation.run(env, call["arguments"])))
                return {
                    "id": call["id"],
                    "operation": operation.name,
                    "data": data,
                    "records": documents_of(operation.records_of(env, call["arguments"], data)),
                    **({"note": note} if note else {}),
                }
            if scope.mode == MODE_READ_ONLY:
                return refused(call, env._("This conversation is in Read only, so nothing is changed."))
            # A change the person may not make now keeps no action and shows no card.
            summary, reason, ask = precheck.checked(env, operation, call["arguments"])
            if reason:
                return refused(call, reason, ask)
            if tier == TIER_SIGN:
                data, step = signing_step_of(env, operation, call["arguments"])
                if step is None:
                    return refused(call, env._("Signing is done on the document, by the person."))
        except REFUSALS as refusal:
            return refused(call, refusal_text(refusal), getattr(refusal, "ask", None))
        except Exception:
            error_id = uuid.uuid4().hex[:8]
            _logger.exception("Assistant operation %s failed, error %s", operation.name, error_id)
            return refused(call, env._("The operation failed, error %s.", error_id))
    # A change with a warning to tick waits for the person's Do it, even in Act.
    to_tick = isinstance(summary, dict) and summaries.unacknowledged(summary, [])
    if tier == TIER_SIGN:
        return kept_to_sign(environment, scope, operation, call, data, step)
    at_once = scope.mode == MODE_ACT and tier == TIER_WRITE and explicit(call["arguments"], scope) and not to_tick
    with environment() as env:
        action, withdrawn = actions.propose(env, scope.conversation_id, scope.mode, operation, call, summary)
        if at_once:
            action = actions.run(env, action.id)
        values = actions.action_values(env, action)
        cards = [actions.action_values(env, card) for card in withdrawn]
    answer = {"id": call["id"], "operation": operation.name, "action": values}
    if cards:
        answer["withdrawn"] = cards
    if values["state"] == ACTION_DONE:
        answer["data"] = values["result"]
        answer["note"] = CONFIRMED_NOTE
    elif at_once:
        answer["refused"] = values["result"]["refused"]
    else:
        answer["note"] = SHOWN_NOTE
    return answer
