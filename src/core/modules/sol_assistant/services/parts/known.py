"""The records a conversation knows, which Resolve matches a name against before it looks one up: those its operations
read or listed, those its changes showed, made or changed, and those the person's earlier messages named. A phrase
that names several records, such as "Cadmium and Lead tests of PTN.26.12.0126", is read as one phrase per record."""

import re

from odoo.addons.sol_assistant.constants.assistant import ROLE_OPERATION, ROLE_PERSON
from odoo.addons.sol_assistant.constants.lookup import KNOWN_RECORDS, WORD_SCORE
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.services import lookup
from odoo.addons.sol_assistant.services.records import kept_records, records_in

# The words of a phrase that name no record of their own, folded: what kind of record it is, whose and of what.
FILLER_WORDS = frozenset(
    {"the", "a", "an", "of", "for", "from", "in", "on", "to", "my", "his", "her", "their", "its", "our", "your"}
    | {"test", "tests", "task", "tasks", "sample", "samples", "request", "requests", "report", "reports"}
    | {"order", "orders", "booking", "bookings", "machine", "machines", "record", "records", "two", "both"}
    | {"result", "results", "parameter", "parameters"}
    | {"cua", "cho", "cac", "nhung", "hai", "chi", "tieu", "nhiem", "vu", "viec", "mau", "phep", "thu", "don"}
    | {"hang", "yeu", "cau", "bao", "cao", "may", "lich", "ket", "qua", "thuoc", "trong", "anh", "chi", "em"}
)
# The words of a message that point at records named before, folded.
POINTING_WORDS = frozenset(
    {"these", "those", "them", "they", "both", "his", "her", "their", "it", "its", "this", "that"}
    | {"chung", "ho", "nay", "do", "ay", "kia", "ca hai", "tat ca"}
)
# What joins the records of one phrase: and, và, & or a comma, as whole words.
JOINS = re.compile(r"\s*(?:,|&|\band\b|\bvà\b)\s*", re.IGNORECASE)
# The parent the last record of a phrase is named under, such as "of PTN.26.12.0126", carried to every record of it.
PARENT = re.compile(r"^(?P<core>.+?)\s+(?P<parent>(?:of|for|from|in|của|cho|thuộc|trong)\s+.+)$", re.IGNORECASE)
# The owner the first record of a phrase is named with, such as "Lý Văn Hùng's", carried to every record of it.
OWNER = re.compile(r"^(?P<owner>.+?)['’]s\s+(?P<core>.+)$")
POSSESSIVE = re.compile(r"['’]s$")


def groups(env, stored):
    """The records the conversation knows, a group for each operation answer and each earlier message of the person,
    newest first: an answer's change gives the records it showed, made or changed, any other answer the records its
    data names. Each record is in its newest group only, as the person may read it, at most KNOWN_RECORDS in all."""
    messages = list(stored)
    if messages and messages[-1].role == ROLE_PERSON:
        messages = messages[:-1]
    action_ids = [
        answer["action"]["id"]
        for message in messages
        if message.role == ROLE_OPERATION
        for answer in message.answers or ()
        if isinstance(answer.get("action"), dict) and isinstance(answer["action"].get("id"), int)
    ]
    made = {action.id: action for action in env[MODEL_ASSISTANT_ACTION].browse(action_ids).exists()}
    found, seen, count = [], set(), 0
    for message in reversed(messages):
        if message.role == ROLE_PERSON:
            sources = [records_in(env, message.references or [])]
        elif message.role == ROLE_OPERATION:
            sources = [_answered(env, answer, made) for answer in reversed(message.answers or ())]
        else:
            continue
        for recordsets in sources:
            group = []
            for records in recordsets:
                for record in records.exists()._filtered_access("read"):
                    if (record._name, record.id) not in seen and count < KNOWN_RECORDS:
                        seen.add((record._name, record.id))
                        group.append(record)
                        count += 1
            if group:
                found.append({"answer": message.role == ROLE_OPERATION, "records": group})
    return found


def _answered(env, answer, made):
    """The records an answer names: those of its change, or those its data names."""
    action = made.get((answer.get("action") or {}).get("id"))
    if action:
        return [*kept_records(env, action.documents), *records_in(env, [action.summary, action.result])]
    return records_in(env, answer.get("data"))


def latest(found_groups):
    """The records of the conversation's latest answer or change, which "these" or "them" point at."""
    return next((group["records"] for group in found_groups if group["answer"]), [])


def points(text):
    """Whether the message points at records named before, such as with these, them or his."""
    folded = f" {' '.join(lookup.words_of(lookup.fold(text)))} "
    return any(f" {word} " in folded for word in POINTING_WORDS)


def pieces(text):
    """The phrases of the records a phrase names one by one, each with the owner its first names and the parent its
    last names, such as "Cadmium and Lead tests of PTN.26.12.0126" as "Cadmium tests of PTN.26.12.0126" and "Lead
    tests of PTN.26.12.0126"; the phrase alone when it names one."""
    parts = [part for part in JOINS.split(text.strip()) if part]
    if len({lookup.fold(part) for part in parts}) < 2:
        return [text]
    owner = parent = ""
    if found := OWNER.match(parts[0]):
        owner, parts[0] = f"{found['owner']}'s ", found["core"]
    if found := PARENT.match(parts[-1]):
        parts[-1], parent = found["core"], f" {found['parent']}"
    # The kind the last names, such as tests in "Lead tests", is every one's.
    last = parts[-1].split()
    kind = []
    while len(last) > 1 and lookup.fold(last[-1]) in FILLER_WORDS:
        kind.insert(0, last.pop())
    parts[-1] = " ".join(last)
    suffix = f" {' '.join(kind)}" if kind else ""
    return [f"{owner}{part}{suffix}{parent}" for part in parts]


def content(text):
    """The phrase without the words that name no record of their own, such as tests and of."""
    words = [word for word in text.split() if lookup.fold(POSSESSIVE.sub("", word)) not in FILLER_WORDS]
    return " ".join(words) or text


def describes(text, record, carried=""):
    """Whether every word of the phrase that names something, such as Cadmium and PTN.26.12.0126 in "Cadmium tests of
    PTN.26.12.0126", is a word of the record's code, its name or `carried`, the names it carries."""
    words = [POSSESSIVE.sub("", word) for word in lookup.words_of(lookup.fold(text))]
    words = [word for word in words if word and word not in FILLER_WORDS]
    if not words:
        return False
    code = lookup.described(record)["code"] or ""
    known = lookup.words_of(lookup.fold(f"{code} {record.display_name} {carried}"))
    keys = {lookup.code_key(word) for word in known if any(char.isdigit() for char in word)}
    for word in words:
        if any(char.isdigit() for char in word):
            if lookup.code_key(word) not in keys:
                return False
        elif not any(lookup.ratio(word, name) >= WORD_SCORE for name in known):
            return False
    return True
