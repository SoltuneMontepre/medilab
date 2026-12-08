"""Cancelling an action of the assistant the person has not made yet."""

from odoo.addons.sol_assistant.constants.assistant import ACTION_CANCELLED, ACTION_OPEN_STATES
from odoo.addons.sol_assistant.services.actions import locked, plan_of


def cancel(env, action_id):
    """The person's own action, cancelled when it was still proposed or waiting and left as it is in any other
    state; its row is locked first, so it is not made at the same moment. Another person's action, or an id with no
    action, is not found, as for Do it. Cancelling a plan's first action cancels the plan.

    cancel(env, 41).state  # "cancelled"; "done" for an action that was already made
    """
    action = locked(env, action_id)
    for member in plan_of(action):
        if member.state in ACTION_OPEN_STATES:
            member.state = ACTION_CANCELLED
    return action
