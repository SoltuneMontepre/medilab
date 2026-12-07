"""A call of the model run by its operation's tier. Only reads run for now: a read runs in a transaction that is rolled
back, so it writes nothing whatever it does. Changes, with Ask first, Act and the signing dialog, are added here by
their tier."""

import json
import logging
import uuid

from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services.operations import OperationRefused

_logger = logging.getLogger(__name__)


def as_json(value):
    """A handler's answer as plain JSON, with dates and other values as text."""
    return json.loads(json.dumps(value, default=str))


def refused(call, message):
    return {"id": call["id"], "operation": call["operation"], "refused": message}


def run_read(env, environment, operation, call):
    return {"id": call["id"], "operation": operation.name, "data": as_json(operation.run(env, call["arguments"]))}


def refuse_change(env, environment, operation, call):
    return refused(call, env._("This conversation is in Read only, so nothing is changed."))


# How a call runs, by its operation's tier: given the person's environment, whose transaction is rolled back, and
# `environment`, which opens one that is committed.
BY_TIER = {TIER_READ: run_read}


def dispatch(environment, offered, call):
    """The answer of a call: the operation's data, or why it was refused. `environment` opens the person's
    environment in a transaction of its own; `offered` are the operations the model was given."""
    with environment(commit=False) as env:
        operation = offered.get(call["operation"])
        if operation is None:
            return refused(call, env._("There is no operation %s.", call["operation"]))
        try:
            run = BY_TIER.get(operation.tier_for(env, call["arguments"]), refuse_change)
            return run(env, environment, operation, call)
        except (OperationRefused, UserError, AccessError, ValidationError) as refusal:
            return refused(call, str(refusal.args[0] if refusal.args else refusal))
        except Exception:
            error_id = uuid.uuid4().hex[:8]
            _logger.exception("Assistant operation %s failed, error %s", operation.name, error_id)
            return refused(call, env._("The operation failed, error %s.", error_id))
