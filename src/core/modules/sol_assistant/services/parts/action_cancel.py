"""Cancelling an action of the assistant the person has not made yet."""

from odoo.addons.sol_assistant.constants.assistant import ACTION_CANCELLED, ACTION_OPEN_STATES
from odoo.addons.sol_assistant.services.actions import locked


def cancel(env, action_id):
    """The person's own action, cancelled when it was still proposed or waiting and left as it is in any other
    state; its row is locked first, so it is not made at the same moment. Another person's action, or an id with no
    action, is not found, as for Do it.

    cancel(env, 41).state  # "cancelled"; "done" for an action that was already made
    """
    action = locked(env, action_id)
    if action.state in ACTION_OPEN_STATES:
        action.state = ACTION_CANCELLED
    return action
