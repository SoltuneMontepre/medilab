"""Whether the person may make a change now, asked before its card is shown."""

from odoo.addons.sol_assistant.services.actions import REFUSALS, refusal_text
from odoo.addons.sol_assistant.services.operations import check_arguments


class Undone(Exception):
    """Ends the savepoint of a check, so that nothing the summary wrote is kept."""


def worked_out(env, operation, arguments):
    """Check the arguments and work the summary out, then end the savepoint around the call."""
    check_arguments(env, operation.input_schema, arguments)
    if operation.summary:
        operation.summary(env, arguments)
    raise Undone


def allowed(env, operation, arguments):
    """None when the person may make the change of the operation with these arguments now, else the plain reason
    they may not, as the screen would refuse it. The operation's summary is worked out in a savepoint that is always
    rolled back, and a refusal of the arguments, the person's rights or the business rules is its message. An
    operation without a summary, which only reads, is allowed.

    allowed(env, declared_operations()["task.update"], {"task_id": 7, "name": ""})
    # "A task's name cannot be empty."
    """
    try:
        with env.cr.savepoint():
            worked_out(env, operation, arguments)
    except Undone:
        return None
    except REFUSALS as refusal:
        return refusal_text(refusal)
