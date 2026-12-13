"""The events the panel is given, as they happen while a turn streams and again from the stored messages when a
conversation is opened: the panel builds each reply from them the same way."""

from odoo.addons.sol_assistant.constants.assistant import SUMMARY_SIGN
from odoo.addons.sol_assistant.constants.guide import GUIDE_WHERE
from odoo.addons.sol_assistant.constants.operations import SHOWN_PLAN, SHOWN_QUESTION
from odoo.addons.sol_assistant.services.parts.signing import dialog_event
from odoo.addons.sol_assistant.services.questions import question_of

# A step's state.
STEP_RUNNING = "running"
STEP_DONE = "done"
STEP_REFUSED = "refused"
STEP_FAILED = "failed"
STEP_SKIPPED = "skipped"
# A step of a plan card's line: something code does, not a call of the model.
KIND_WORK = "work"


def person(message_id, text, images, at, action_id=False, named=(), files=()):
    """A message of the person, with its images as id and name, its documents as id, name, type and size, the chips
    of the records it names, such as the answer they chose, and when it was sent, in UTC; `action` is the id of the
    change they made with Do it, for the message that goes on with the turn after it."""
    return {
        "type": "person",
        "id": message_id,
        "text": text,
        "images": images,
        "files": list(files),
        "records": list(named),
        "at": at,
        "action": action_id,
    }


def reply(message_id, at):
    """The start of the assistant's reply to the person's message, and when it was written, in UTC."""
    return {"type": "reply", "id": message_id, "at": at}


def writing():
    """The model writes a text, which is shown once it is checked."""
    return {"type": "writing"}


def text(written):
    """A text of the reply, whole."""
    return {"type": "text", "text": written}


def step(call_id, labels, state):
    """A call the assistant runs, shown by what it does while it runs and once it is done; a later event of the same
    id changes its state."""
    return {"type": "step", "id": call_id, "label": labels[0], "done_label": labels[1], "state": state}


def plan_step(action_id, index, labels, state):
    """A line of a plan card as Do it makes it: running, then done, failed, or skipped after an earlier line failed.
    It ticks the card's line, and is not drawn in the reply's own steps."""
    return {
        "type": "step",
        "id": f"plan-{action_id}-{index}",
        "kind": KIND_WORK,
        "label": labels[0],
        "done_label": labels[1],
        "state": state,
        "action": action_id,
        "index": index,
    }


def plan(steps):
    """The reply's plan, replacing the one shown."""
    return {"type": "plan", "steps": steps}


def action(values):
    """A change the assistant proposes or made, shown as a card; a later event of the same id changes it."""
    return {"type": "action", "action": values}


def withdrawn(values):
    """A change of an earlier turn that a change of this turn replaces, so its card shows withdrawn where it is."""
    return {"type": "action", "action": values, "decided": True}


def sign(values):
    """A document the person signs in its own signing dialog, from a sign call's action, whose summary is the signing
    step: the client opens the dialog, or says what refuses the signature and what to set up first, and reports the
    dialog's end with the action's id. The action's state says how the signing stands, so a conversation opened
    again shows it as it is."""
    step = values["summary"]
    return {
        **dialog_event(step),
        "action_id": values["id"],
        "needs": step.get("needs", []),
        "state": values["state"],
    }


def is_signing(values):
    """Whether an action is a sign call's, shown as its document to sign rather than as a card."""
    return isinstance(values.get("summary"), dict) and values["summary"].get("kind") == SUMMARY_SIGN


def records(shown):
    """The records an answer is about, as chips: the panel shows their codes and names in the reply as chips."""
    return {"type": "records", "records": shown}


def question(call_id, asked, shown):
    """A question the assistant asks the person, with its answers: the records it offers as chips, in its order, or
    the values, or the kind of value to write. A question of several records says so, with the records ticked at
    first, each by its model and id."""
    by_key = {(chip["model"], chip["id"]): chip for chip in shown}
    offered = [by_key.get((record["model"], record["suggested_id"])) for record in asked["records"]]
    event = {
        "type": "question",
        "id": call_id,
        "kind": asked["kind"],
        "text": asked["text"],
        "records": [chip for chip in offered if chip],
        "options": asked["options"],
        "value": asked["value"],
        "placeholder": asked["placeholder"],
    }
    if asked.get("multiple"):
        event["multiple"] = True
        event["chosen"] = [{"model": record["model"], "id": record["suggested_id"]} for record in asked["chosen"]]
    return event


def answered(question_id, chosen):
    """The person's typed message read as the answer to the open question, with the chip of the record it chose, if
    any; sent first, so the question shows its answer while the reply is written."""
    return {"type": "answered", "question": question_id, "records": list(chosen)}


def guide(call_id, found):
    """Where on MediLab's screens the person does what the assistant cannot do for them, as guide.where answered it."""
    return {"type": "guide", "id": call_id, "guide": found}


def error(message):
    return {"type": "error", "message": message}


def limit(reached):
    """The person or the laboratory is past its daily limit, as limits.reached() gives it: the turn called no model,
    or stopped after its current round."""
    return {"type": "limit", **reached}


def title(conversation_title):
    return {"type": "title", "title": conversation_title}


def done(usage):
    """The end of the turn, with how much of today's limits is used."""
    return {"type": "done", "usage": usage}


def call_started(operation, call, labels):
    """The events of a call the model made, before it runs: a step by its labels, unless its operation is shown
    otherwise or changes something, which shows as its action once it is kept."""
    if operation is not None and (operation.shown in (SHOWN_PLAN, SHOWN_QUESTION) or operation.changes):
        return []
    return [step(call["id"], labels, STEP_RUNNING)]


def call_answered(operation, call, labels, answer, shown=()):
    """The events of a call once it has its answer: its action, the step done or refused and the card of guide.where
    after its step, or the plan it answered,
    then the chips `shown` of the records it is about and the question it asks."""
    if "action" in answer:
        # An action of a plan other than its first is a line of the first's card.
        if answer["action"].get("plan"):
            return []
        return [sign(answer["action"]) if is_signing(answer["action"]) else action(answer["action"])]
    refused = "refused" in answer
    if operation is not None and operation.shown == SHOWN_QUESTION:
        answered = []
    elif operation is not None and operation.shown == SHOWN_PLAN:
        answered = [] if refused else [plan(answer["data"]["steps"])]
    else:
        answered = [step(call["id"], labels, STEP_REFUSED if refused else STEP_DONE)]
        if call["operation"] == GUIDE_WHERE and not refused:
            answered.append(guide(call["id"], answer["data"]))
    asked = question_of(answer)
    return [
        *answered,
        *([records(list(shown))] if shown else []),
        *([question(call["id"], asked, shown)] if asked else []),
    ]
