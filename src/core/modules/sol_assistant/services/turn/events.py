"""The events the panel is given, as they happen while a turn streams and again from the stored messages when a
conversation is opened: the panel builds each reply from them the same way."""

from odoo.addons.sol_assistant.constants.operations import SHOWN_PLAN

# A step's state.
STEP_RUNNING = "running"
STEP_DONE = "done"
STEP_REFUSED = "refused"


def person(message_id, text, images, at, action_id=False):
    """A message of the person, with its images as id and name, and when it was sent, in UTC; `action` is the id of
    the change they made with Do it, for the message that goes on with the turn after it."""
    return {"type": "person", "id": message_id, "text": text, "images": images, "at": at, "action": action_id}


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


def records(shown):
    """The records an answer is about, as chips: the panel shows their codes and names in the reply as chips."""
    return {"type": "records", "records": shown}


def suggest(call_id, text, shown):
    """The records closest to a name or code that matched none clearly, as chips, for the person to choose from."""
    return {"type": "suggest", "id": call_id, "text": text, "records": shown}


def choices_of(answer):
    """The choices an answer suggests to the person, of a name or code that matched no record clearly."""
    data = answer.get("data")
    return (data.get("choices") if isinstance(data, dict) else None) or []


def suggestions(call, answer, shown):
    """The suggest event of an answer that gives choices, its chips in the order of the choices; none otherwise."""
    choices = choices_of(answer)
    if not choices:
        return []
    data = answer["data"]
    by_key = {(chip["model"], chip["id"]): chip for chip in shown}
    ordered = [
        by_key[key] for key in ((choice["model"], choice["suggested_id"]) for choice in choices) if key in by_key
    ]
    return [suggest(call["id"], data.get("text", ""), ordered)] if ordered else []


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


def call_answered(operation, call, label, answer, shown=()):
    """The events of a call once it has its answer: its action, the step done or refused, or the plan it answered,
    then the chips `shown` of the records it is about and the choices it suggests."""
    if "action" in answer:
        return [action(answer["action"])]
    refused = "refused" in answer
    if operation is not None and operation.shown == SHOWN_PLAN:
        answered = [] if refused else [plan(answer["data"]["steps"])]
    else:
        answered = [step(call["id"], label, STEP_REFUSED if refused else STEP_DONE)]
    return [*answered, records(list(shown)), *suggestions(call, answer, shown)] if shown else answered
