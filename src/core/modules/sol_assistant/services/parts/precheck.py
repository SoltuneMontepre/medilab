"""Whether the person may make a change now, asked before its card is shown: the operation's own refusal, or the
editing lock another person holds on the document the change is on."""

from datetime import UTC

from odoo.addons.sol_assistant.services.actions import REFUSALS, as_json, refusal_text
from odoo.addons.sol_assistant.services.operations import check_arguments
from odoo.addons.sol_laboratory.constants.models import MODEL_DOCUMENT_LOCK


class Undone(Exception):
    """Ends the savepoint of a check, so that nothing the summary wrote is kept; it carries the summary worked out."""

    def __init__(self, summary=None):
        super().__init__()
        self.summary = summary


def worked_out(env, operation, arguments):
    """Check the arguments and work the summary out, as plain values, then end the savepoint around the call."""
    check_arguments(env, operation.input_schema, arguments)
    raise Undone(as_json(operation.summary(env, arguments)) if operation.summary else None)


def held_by_another(env, summary):
    """The editing lock another person holds on the document of a summary, as the document's form says it: who
    holds it, since when, the form's own sentence and whether the person already asked to be told when it is free.
    None when the summary names no document, the document takes no lock, or nobody else holds one.

    {"locked_by": "Lan", "since": "2026-12-08T03:42:00+00:00",
     "message": "Lan is editing Call the customer since 10:42.", "watched": False}
    """
    document = (summary or {}).get("document") or {}
    model, record_id = document.get("model"), document.get("id")
    if not record_id or model not in env or "lock_message" not in env[model]._fields:
        return None
    record = env[model].browse(record_id)
    if not record.lock_message:
        return None
    # The lock the form's sentence is about: the document's, in force, of someone else.
    lock = env[MODEL_DOCUMENT_LOCK]._active(record)._fresh()._of_others()[:1]
    return {
        "locked_by": lock.user_id.name or "",
        "since": lock.create_date.replace(tzinfo=UTC).isoformat() if lock.create_date else None,
        "message": record.lock_message,
        "watched": bool(record.lock_watched),
    }


def check(env, operation, arguments):
    """What stands in the way of the change of the operation with these arguments now: `summary`, the change as its
    card shows it; `reason`, the plain reason the person may not make it, as the screen would refuse it; `ask`, the
    question that settles the reason, when the refusal gives one; and `lock`, the editing lock another person holds on
    its document, which is its own reason in the words of the document's form. The summary is worked out once, in a
    savepoint that is always rolled back.

    check(env, declared_operations()["task.update"], {"task_id": 7, "note": "Ask for Hoa"})
    # {"summary": {...}, "reason": "Lan is editing Call the customer since 10:42.",
    #  "ask": None, "lock": {"locked_by": "Lan", "since": "2026-12-08T03:42:00+00:00", "message": "...",
    #  "watched": False}}
    """
    try:
        with env.cr.savepoint():
            worked_out(env, operation, arguments)
    except Undone as undone:
        lock = held_by_another(env, undone.summary)
        return {"summary": undone.summary, "reason": lock["message"] if lock else None, "ask": None, "lock": lock}
    except REFUSALS as refusal:
        return {"summary": None, "reason": refusal_text(refusal), "ask": getattr(refusal, "ask", None), "lock": None}
    return {"summary": None, "reason": None, "ask": None, "lock": None}


def checked(env, operation, arguments):
    """The change's summary and None when the person may make it now, else None, the plain reason they may not,
    which for a document another person is editing says who and since when, and the question that settles it.

    checked(env, declared_operations()["task.update"], {"task_id": 7, "name": ""})
    # (None, "A task's name cannot be empty.", None)
    """
    found = check(env, operation, arguments)
    return (None, found["reason"], found["ask"]) if found["reason"] else (found["summary"], None, None)


def allowed(env, operation, arguments):
    """None when the person may make the change of the operation with these arguments now, else the plain reason
    they may not, as the screen would refuse it: a refusal of the arguments, the person's rights or the business
    rules, or that another person is editing the document, with who and since when. An operation without a summary,
    which only reads, is allowed.

    allowed(env, declared_operations()["task.update"], {"task_id": 7, "name": ""})
    # "A task's name cannot be empty."
    """
    return checked(env, operation, arguments)[1]
