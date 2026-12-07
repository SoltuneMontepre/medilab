"""A call of the model run by its operation's tier and the conversation's mode. A read runs in a transaction that is
rolled back, so it writes nothing whatever it does. A change is kept as an action first: it is made at once only in Act,
when it is the person's own work and names only records the conversation has read; otherwise it is shown to the person
to decide."""

import logging
import uuid
from dataclasses import dataclass, field

from odoo.addons.sol_assistant.constants.assistant import ACTION_DONE, MODE_ACT, MODE_READ_ONLY
from odoo.addons.sol_assistant.constants.operations import TIER_READ, TIER_SIGN, TIER_WRITE
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services.actions import REFUSALS, as_json, refusal_text
from odoo.addons.sol_assistant.services.operations import check_arguments
from odoo.addons.sol_assistant.services.parts import precheck, summaries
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


@dataclass
class CallScope:
    """What a call runs within: the conversation, its mode and the ids of the records its answers gave."""

    conversation_id: int
    mode: str
    known_ids: set = field(default_factory=set)

    def learn(self, answer):
        """Remember the ids of the records an answer gave."""
        self.known_ids |= ids_in(answer.get("data"))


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


def explicit(arguments, scope):
    """Whether every record the arguments name by id is one the conversation has read."""
    named = {value for key, value in arguments.items() if key.endswith("_id") and isinstance(value, int)}
    return named <= scope.known_ids


def refused(call, message):
    return {"id": call["id"], "operation": call["operation"], "refused": message}


def dispatch(environment, offered, call, scope):
    """The answer of a call: the operation's data with the records it is about, its action, or why it was refused.
    `environment` opens the person's environment in a transaction of its own; `offered` are the operations the model
    was given."""
    with environment(commit=False) as env:
        operation = offered.get(call["operation"])
        if operation is None:
            return refused(call, env._("There is no operation %s.", call["operation"]))
        try:
            check_arguments(env, operation.input_schema, call["arguments"])
            tier = operation.tier_for(env, call["arguments"])
            if tier == TIER_READ:
                data = localized(env, as_json(operation.run(env, call["arguments"])))
                return {
                    "id": call["id"],
                    "operation": operation.name,
                    "data": data,
                    "records": documents_of(operation.records_of(env, call["arguments"], data)),
                }
            if scope.mode == MODE_READ_ONLY:
                return refused(call, env._("This conversation is in Read only, so nothing is changed."))
            if tier == TIER_SIGN:
                return refused(call, env._("Signing is done on the document, by the person."))
            # A change the person may not make now keeps no action and shows no card.
            summary, reason = precheck.checked(env, operation, call["arguments"])
            if reason:
                return refused(call, reason)
        except REFUSALS as refusal:
            return refused(call, refusal_text(refusal))
        except Exception:
            error_id = uuid.uuid4().hex[:8]
            _logger.exception("Assistant operation %s failed, error %s", operation.name, error_id)
            return refused(call, env._("The operation failed, error %s.", error_id))
    # A change with a warning to tick waits for the person's Do it, even in Act.
    to_tick = isinstance(summary, dict) and summaries.unacknowledged(summary, [])
    at_once = scope.mode == MODE_ACT and tier == TIER_WRITE and explicit(call["arguments"], scope) and not to_tick
    with environment() as env:
        action = actions.propose(env, scope.conversation_id, scope.mode, operation, call, summary)
        if at_once:
            action = actions.run(env, action.id)
        values = actions.action_values(env, action)
    answer = {"id": call["id"], "operation": operation.name, "action": values}
    if values["state"] == ACTION_DONE:
        answer["data"] = values["result"]
        answer["note"] = CONFIRMED_NOTE
    elif at_once:
        answer["refused"] = values["result"]["refused"]
    else:
        answer["note"] = SHOWN_NOTE
    return answer
