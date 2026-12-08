"""The person's typed answer to the question the assistant asked, read before the model reads it: a yes, a no, or the
name, code or place of a choice resolves as the click of that answer would, so a typed "yes" chooses the record asked
about. A message that answers nothing is a new message."""

import re

from odoo.addons.sol_assistant.constants.assistant import ROLE_OPERATION, ROLE_PERSON
from odoo.addons.sol_assistant.constants.lookup import WORDS_SCORE
from odoo.addons.sol_assistant.constants.questions import QUESTION_RECORDS, QUESTION_YES_NO
from odoo.addons.sol_assistant.services.lookup import code_key, described, fold, name_score, readings
from odoo.addons.sol_assistant.services.parts.known import JOINS
from odoo.addons.sol_assistant.services.questions import question_of

# The words of a yes and of a no, folded as the lookup folds them, in English and Vietnamese.
YES_WORDS = frozenset(
    {"yes", "y", "yeah", "yep", "ok", "okay", "sure", "right", "correct", "that one", "that's the one", "this one"}
    | {"dung", "dung roi", "co", "u", "uh", "vang", "da", "phai", "chinh xac", "dung vay", "duoc"}
)
NO_WORDS = frozenset(
    {"no", "n", "nope", "not that", "not that one", "neither", "none", "none of these", "wrong"}
    | {"khong", "ko", "k", "khong phai", "sai", "khong dung"}
)
# The place of a choice, as a number or a word.
PLACES = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "last": -1,
    "thu nhat": 1,
    "dau tien": 1,
    "thu hai": 2,
    "thu ba": 3,
    "thu tu": 4,
    "thu nam": 5,
    "cuoi": -1,
    "cuoi cung": -1,
}
# The words that choose every record a question of several offers, folded.
ALL_WORDS = frozenset({"all", "both", "all of them", "both of them", "ca hai", "tat ca", "het", "ca"})
FILLER = re.compile(r"^(?:(?:the|so|cai|nguoi|option|number)\s+|#\s*)|\s+(?:one|please|nhe)$")
TRIMMED = " .!?,;:'\"()"
# What the model is told of a question about a record the person already chose.
SETTLED_NOTE = "The person already chose this record in their message. Go on with it, without asking again."
# What the model is told when it asks again the question the person just answered.
REPEATED_NOTE = (
    "The person just answered this question. Never ask it again: go on with their answer, or when they answered No or "
    "None of these, ask them with question_ask, kind value, who or which one they mean."
)
# What the model is told of a message that answers its question with a no.
DECLINED_NOTE = "That is a No: ask me with question_ask, kind value, who or which one I mean, and never look up the same words again."

# What the model is told of a message that answers MediLab's question of which record a name or code is, or which
# number a figure is.
CHOSEN_NOTE = "Do now what my message before your question asked, with what I chose: call its operation."


def asking(messages):
    """The answer whose question ends the conversation's stored messages, which the person has not answered yet, or
    None."""
    for message in reversed(messages):
        if message.role == ROLE_PERSON:
            return None
        if message.role == ROLE_OPERATION:
            for answer in reversed(message.answers or ()):
                if question_of(answer):
                    return answer
    return None


def open_question(messages):
    """The question that ends the conversation's stored messages, which the person has not answered yet, or None."""
    answer = asking(messages)
    return question_of(answer) if answer else None


def asked_in(message):
    """The question an operation message's answers asked, or None."""
    for answer in reversed(message.answers or ()):
        if asked := question_of(answer):
            return asked
    return None


def answering(asked, text):
    """What the model is told of the person's message that follows its question: which question it answers, what to
    do when it is a no, and to act on the earlier request when it chooses the record MediLab asked about."""
    note = f'My message answers your question "{asked["text"]}".'
    if plain(text or "") in NO_WORDS:
        return f"{note} {DECLINED_NOTE}"
    return f"{note} {CHOSEN_NOTE}" if asked.get("about") else note


def plain(text):
    """A typed answer as it is compared: folded, without the marks and the filler words around it."""
    return FILLER.sub("", fold(text).strip(TRIMMED)).strip(TRIMMED)


def placed(text, count):
    """The index of the choice a place names, such as "2" or "the second", or None."""
    words = plain(text)
    place = int(words) if words.isdigit() else PLACES.get(words)
    if place is None or not count:
        return None
    index = count - 1 if place == -1 else place - 1
    return index if 0 <= index < count else None


def named_choice(text, records):
    """The one record of the choices the text names by its name or code, or None."""
    read = readings(text)
    key = code_key(text)
    named = [
        record
        for record in records
        if (key and key == code_key(described(record)["code"]))
        or max(name_score(reading, fold(record.display_name)) for reading in read) >= WORDS_SCORE
    ]
    return named[0] if len(named) == 1 else None


def several(env, asked, text, offered):
    """The records the person's typed message chooses in answer to a question of several records: the ticked ones
    after a yes, every one after all or both, else each choice it names by its place, name or code."""
    words = plain(text)
    if words in YES_WORDS:
        return [
            env[record["model"]].browse(record["suggested_id"])
            for record in asked.get("chosen") or ()
            if record["model"] in env
        ]
    if words in ALL_WORDS:
        return offered
    chosen = []
    for part in JOINS.split(text):
        index = placed(part, len(offered))
        record = offered[index] if index is not None else named_choice(part, offered)
        if not record:
            return []
        if record not in chosen:
            chosen.append(record)
    return chosen


def answered_records(env, asked, text):
    """The records the person's typed message chooses in answer to the question: the record of a yes, or the choice
    named by its name, code or place; empty when it chooses none."""
    offered = [
        env[record["model"]].browse(record["suggested_id"]).exists()
        for record in asked.get("records") or ()
        if record["model"] in env
    ]
    offered = [record for record in offered if record]
    words = plain(text)
    if asked["kind"] == QUESTION_YES_NO:
        return offered[:1] if words in YES_WORDS else []
    if asked["kind"] != QUESTION_RECORDS or words in NO_WORDS:
        return []
    if asked.get("multiple"):
        return several(env, asked, text, offered)
    index = placed(text, len(offered))
    if index is not None:
        return [offered[index]]
    if len(offered) == 1 and words in YES_WORDS:
        return offered
    chosen = named_choice(text, offered)
    return [chosen] if chosen else []


def typed_references(env, asked, text):
    """The references of a typed message that answers the open question, as a click on its answer would give them."""
    if not asked or not text:
        return []
    return [{"model": record._name, "id": record.id} for record in answered_records(env, asked, text)]


def settled(env, answer, named):
    """An operation's answer that asks about a record the person's message already chose, as that record found, so the
    turn goes on with it and never asks the same question twice; any other answer as it is."""
    asked = question_of(answer)
    if not asked or not named:
        return answer
    chosen = [
        record
        for record in asked.get("records") or ()
        if {"model": record["model"], "id": record["suggested_id"]} in named
    ]
    if not chosen:
        return answer
    record = env[chosen[0]["model"]].browse(chosen[0]["suggested_id"])
    return {
        **answer,
        "data": {"found": {**described(record), "id": record.id}, "note": SETTLED_NOTE},
        "records": [{"model": record._name, "id": record.id}],
    }


def asked_key(asked):
    """What makes two questions the same: their kind, their text and the records they offer."""
    offered = sorted((record["model"], record["suggested_id"]) for record in asked.get("records") or ())
    return asked["kind"], asked["text"], tuple(offered)


def repeated(answer, answered):
    """An operation's answer that asks again the question the person's message answered, as refused, so the model goes
    on instead of asking twice; any other answer as it is."""
    asked = question_of(answer)
    if not asked or not answered or asked_key(asked) != asked_key(answered):
        return answer
    return {"id": answer["id"], "operation": answer["operation"], "refused": REPEATED_NOTE}
