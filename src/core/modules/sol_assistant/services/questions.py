"""The questions the assistant asks the person. A question is part of an operation's answer, which the turn sends as a
question event with its answers and ends with; the person answers with one click or by writing."""

from odoo.addons.sol_assistant.constants.questions import (
    ASKED_NOTE,
    QUESTION_OPTIONS,
    QUESTION_VALUE,
    QUESTION_VALUES,
    VALUE_TEXT,
)


def question(kind, text, records=(), options=(), value=VALUE_TEXT, placeholder="", multiple=False, chosen=()):
    """A question of a kind, with the records or values it offers; a record is given by its model and its id as
    suggested_id, which does not count as a record the conversation has read. A question of `multiple` records lets
    the person choose several, the `chosen` ones ticked at first."""
    asked = {
        "kind": kind,
        "text": text,
        "records": [{"model": record._name, "suggested_id": record.id} for record in records],
        "options": list(options),
        "value": value,
        "placeholder": placeholder,
    }
    if multiple:
        asked["multiple"] = True
        asked["chosen"] = [{"model": record._name, "suggested_id": record.id} for record in chosen]
    return asked


def choice(text, options):
    """A question that asks the person to choose one of the options: as buttons for two to five, else as a value
    they write."""
    options = [option for option in options if option]
    if 2 <= len(options) <= QUESTION_OPTIONS:
        return question(QUESTION_VALUES, text, options=options)
    return question(QUESTION_VALUE, text)


def asked(found_question, note=ASKED_NOTE, **data):
    """An operation's answer that asks the person a question, with what the model is told of it."""
    return {**data, "question": found_question, "note": note}


def question_of(answer):
    """The question an operation's answer asks, or None."""
    data = answer.get("data")
    return data.get("question") if isinstance(data, dict) else None


def question_records(env, data):
    """The records a question in an operation's data offers."""
    found = (data or {}).get("question") or {}
    return [
        env[offered["model"]].browse(offered["suggested_id"])
        for offered in found.get("records") or ()
        if offered["model"] in env
    ]
