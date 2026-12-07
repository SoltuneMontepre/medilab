"""The events the panel is given, as they happen while a turn streams and again from the stored messages when a
conversation is opened: the panel builds each reply from them the same way."""

from odoo.addons.sol_assistant.constants.operations import SHOWN_PLAN

# A step's state.
STEP_RUNNING = "running"
STEP_DONE = "done"
STEP_REFUSED = "refused"


def person(message_id, text, images, at):
    """A message of the person, with its images as id and name, and when it was sent, in UTC."""
    return {"type": "person", "id": message_id, "text": text, "images": images, "at": at}


def reply(message_id, at):
    """The start of the assistant's reply to the person's message, and when it was written, in UTC."""
    return {"type": "reply", "id": message_id, "at": at}


def text(written):
    return {"type": "text", "text": written}


def step(call_id, label, state):
    """A call the assistant runs, shown by what it does; a later event of the same id changes its state."""
    return {"type": "step", "id": call_id, "label": label, "state": state}


def plan(steps):
    """The reply's plan, replacing the one shown."""
    return {"type": "plan", "steps": steps}


def action(values):
    """A change the assistant proposes or made, shown as a card; a later event of the same id changes it."""
    return {"type": "action", "action": values}


def error(message):
    return {"type": "error", "message": message}


def title(conversation_title):
    return {"type": "title", "title": conversation_title}


def done(usage):
    """The end of the turn, with how much of today's limits is used."""
    return {"type": "done", "usage": usage}


def call_started(operation, call, label):
    """The events of a call the model made, before it runs: a step by its label, unless its operation is shown
    otherwise or changes something, which shows as its action once it is kept."""
    if operation is not None and (operation.shown == SHOWN_PLAN or operation.changes):
        return []
    return [step(call["id"], label, STEP_RUNNING)]


def call_answered(operation, call, label, answer):
    """The events of a call once it has its answer: its action, the step done or refused, or the plan it answered."""
    if "action" in answer:
        return [action(answer["action"])]
    refused = "refused" in answer
    if operation is not None and operation.shown == SHOWN_PLAN:
        return [] if refused else [plan(answer["data"]["steps"])]
    return [step(call["id"], label, STEP_REFUSED if refused else STEP_DONE)]
