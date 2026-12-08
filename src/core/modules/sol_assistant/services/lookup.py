"""Finding a record by the name or code the person wrote, as they may write it: in another case, without Vietnamese
accents, with the keys of Telex or VNI typing left in, or misspelt. One clear match is taken as the record meant;
otherwise the closest records are suggested, among those the person may read, or give a task to for an assignee."""

import re
import unicodedata
from difflib import SequenceMatcher

from odoo.fields import Domain

from odoo.addons.sol_assistant.constants.lookup import (
    CLOSE_SCORE,
    CODE_LOOKALIKES,
    FIND_NOTE,
    LOOKUP_KINDS,
    LOOKUP_MARGIN,
    LOOKUP_POOL,
    SUGGEST_SCORE,
    SUGGESTIONS,
    WHOLE_SCORE,
    WORD_SCORE,
    WORDS_SCORE,
)
from odoo.addons.sol_assistant.constants.questions import QUESTION_RECORDS, QUESTION_VALUE, QUESTION_YES_NO
from odoo.addons.sol_assistant.services.operations import OperationRefused
from odoo.addons.sol_assistant.services.questions import asked, question
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_PERSON, MODEL_TASK, MODEL_TEST_REQUEST

# A Telex tone key: after a vowel, or at the end of a word.
TELEX_TONE = re.compile(r"(?<=[aeiouyw])[sfrxj]|(?<=\w)[sfrxj]$")
TELEX_DOUBLED = re.compile(r"([aeo])\1")
TELEX_HORN = re.compile(r"([aou])w")
# A VNI tone or mark: digits after a vowel or d, or at the end of a word.
VNI_KEYS = re.compile(r"(?<=[aeiouyd])[1-9]+|(?<=[a-z])[1-9]+(?=\s|$)")
# The marks around a word that are not part of it.
WORD_MARKS = ":;,.!?()[]\"'"
CODE_SEPARATORS = re.compile(r"[\s\-_./]")
LIKE_WILDCARDS = re.compile(r"([%_\\])")


def fold(text):
    """A text in lower case, without accents, đ written d and runs of spaces as one."""
    text = (text or "").replace("đ", "d").replace("Đ", "D")
    plain = "".join(char for char in unicodedata.normalize("NFD", text) if unicodedata.category(char) != "Mn")
    return " ".join(plain.lower().split())


def telex_word(word):
    """A folded word with the keys of Telex typing undone: tone keys, doubled vowels, w after a vowel and dd."""
    word = TELEX_TONE.sub("", word).replace("dd", "d")
    return TELEX_HORN.sub(r"\1", TELEX_DOUBLED.sub(r"\1", word))


def readings(text):
    """The ways a text may be meant, folded: as typed, then as Telex, then as VNI typing."""
    folded = fold(text)
    found = [folded, " ".join(telex_word(word) for word in folded.split()), VNI_KEYS.sub("", folded)]
    return list(dict.fromkeys(reading for reading in found if reading))


def code_key(text):
    """A code as it is compared: in upper case, without spaces or separators, O read as 0, and L and I as 1."""
    return CODE_SEPARATORS.sub("", (text or "").upper()).translate(CODE_LOOKALIKES)


def letters(key):
    """The letters of a code's key, such as P, T and N of PTN.26.12.0037."""
    return {char for char in key if char.isalpha()}


def ratio(first, second):
    return SequenceMatcher(None, first, second).ratio()


def words_of(text):
    """The words of a folded text, without the marks around them, such as the colon of "Report posting:"."""
    return [word for word in (word.strip(WORD_MARKS) for word in text.split()) if word]


def name_score(reading, name):
    """How close a folded reading is to a folded name: 1 when they are the same, without the marks around their
    words, WORDS_SCORE when each word of the reading is one of the name's, else the share of its words close to one
    of the name's, each counted by how close, or how close the whole texts are when they are close, such as a name
    written without its spaces. A word with a digit that is not one of the name's, such as another report's number,
    names another record: 0."""
    words, name_words = words_of(reading), words_of(name)
    if not words or not name_words:
        return 0.0
    if any(any(char.isdigit() for char in word) and word not in name_words for word in words):
        return 0.0
    if words == name_words:
        return 1.0
    if set(words) <= set(name_words):
        return WORDS_SCORE
    closest = (max(ratio(word, known) for known in name_words) for word in words)
    by_words = sum(value for value in closest if value >= WORD_SCORE) / len(words)
    whole = ratio(reading, name)
    return max(by_words, whole if whole >= WHOLE_SCORE else 0.0)


def score(text, read, code, name):
    """How close a record of that code and name is to the text, read in each of its readings."""
    best = max((name_score(reading, fold(name)) for reading in read), default=0.0) if name else 0.0
    if code:
        key, known = code_key(text), code_key(code)
        if key == known:
            return 1.0
        # Only a text with a digit is compared with codes as a code, so a name is not suggested a code, and only with
        # codes that have its letters, so an order's number is not suggested a sample's code.
        if any(char.isdigit() for char in key) and letters(key) <= letters(known):
            best = max(best, ratio(key, known))
    return best


def fields_of(records):
    """The fields a record is named by: its char code, and the field its name is read from."""
    code = "code" if records._fields.get("code") and records._fields["code"].type == "char" else None
    name = records._rec_name if records._rec_name in records._fields else None
    return code, name if name != code else None


def pool(env, model, text):
    """The records of a model compared with the text, as the person reads them: those whose code or name has a word of
    it, and the latest."""
    records = env[model]
    named_by = [field for field in fields_of(records) if field]
    words = [word for word in {*text.split(), *fold(text).split()} if len(word) > 1]
    hinted = records.browse()
    if named_by and words:
        hinted = records.search(
            Domain.OR(Domain(field, "ilike", word) for field in named_by for word in words), limit=LOOKUP_POOL
        )
    return hinted | records.search([], limit=LOOKUP_POOL)


def scored(env, model, text):
    """The records of a model with their score, closest first; one that is not close is left out."""
    records = pool(env, model, text)
    code_field, name_field = fields_of(records)
    read = readings(text)
    found = []
    for record in records:
        value = score(text, read, record[code_field] if code_field else "", record[name_field] if name_field else "")
        if value >= SUGGEST_SCORE:
            found.append((value, record))
    return sorted(found, key=lambda pair: -pair[0])


def assignable(env, found):
    """The scored people and departments the person may give a task to."""
    tasks = env[MODEL_TASK]
    if not tasks._may_assign() and not tasks._may_create():
        raise OperationRefused(env._("You may not assign tasks."))
    kept = []
    for model, allowed in ((MODEL_PERSON, tasks._assignable_people), (MODEL_DEPARTMENT, tasks._assignable_departments)):
        ids = [record.id for _value, record in found if record._name == model][: SUGGESTIONS * 4]
        allowed_ids = set(allowed([("id", "in", ids)]).ids) if ids else set()
        kept += [(value, record) for value, record in found if record._name == model and record.id in allowed_ids]
    return sorted(kept, key=lambda pair: -pair[0])


def chosen(found):
    """The record meant, when one is clearly closest: the only one the same, the only one with every word, or one
    close and closer than every other; else None."""
    best = closest(found)
    if not best:
        return None
    if best[0][0] >= WORDS_SCORE:
        return best[0][1] if len(best) == 1 else None
    top = best[0][0]
    if top >= CLOSE_SCORE and (len(best) == 1 or best[1][0] <= top - LOOKUP_MARGIN):
        return best[0][1]
    return None


def closest(found):
    """The scored records of the closest kind of match: those the same, else those with every word, else all."""
    for least in (1.0, WORDS_SCORE):
        best = [(value, record) for value, record in found if value >= least]
        if best:
            return best
    return found


def described(record):
    """A record as the model is told of it, its name and code as they are stored."""
    # sudo: the name of the document type, which every internal user sees on the screen.
    kind = record.env["ir.model"].sudo()._get(record._name).name or record._description
    code_field, _name_field = fields_of(record)
    return {
        "type": kind,
        "model": record._name,
        "code": (record[code_field] or "") if code_field else "",
        "name": record.display_name or "",
    }


def not_found(env, kind, text):
    """The question of a text that is close to no record: whom or which one the person means."""
    if kind in ("person", "assignee"):
        return question(
            QUESTION_VALUE,
            env._("I couldn't find anyone named %s. Who do you mean?", text),
            placeholder=env._("Their name"),
        )
    return question(
        QUESTION_VALUE, env._("I couldn't find %s. Which one do you mean?", text), placeholder=env._("Its name or code")
    )


def ordered(env, text):
    """The test requests the order of that number was made for, as the person may read them; the order's number
    names its test request also for a person who may not read orders."""
    number = LIKE_WILDCARDS.sub(r"\\\1", text.strip())
    requests = env[MODEL_TEST_REQUEST]
    ids = set(requests.search([("order_number", "=ilike", number)]).ids)
    order_model = LOOKUP_KINDS["order"][0]
    if order_model in env and "test_request_id" in env[order_model]._fields:
        # sudo: only the order of the number the person wrote is read, for the test request they may read.
        ids |= set(env[order_model].sudo().search([("name", "=ilike", number)]).test_request_id.ids)
    return requests.search([("id", "in", list(ids))]) if ids else requests


def find(env, kind, text):
    """The record the text names, as found, when one matches clearly; otherwise the question of which record the
    person means, with the closest records as its choices, then the others alike, such as those sharing a word, or of
    whom they mean when none is alike. A choice's id is
    given as suggested_id, which does not count as a record the conversation has read: a suggestion is only a
    question, so a change to one is shown to the person until they choose it."""
    models = [model for model in LOOKUP_KINDS[kind] if model in env]
    if not models:
        raise OperationRefused(env._("There are no such records in this database."))
    if kind in ("test_request", "order") and len(by_order := ordered(env, text)) == 1:
        if kind == "test_request" or not any(env[model].has_access("read") for model in models):
            return {"found": {**described(by_order), "id": by_order.id}}
    models = [model for model in models if env[model].has_access("read")]
    if not models:
        raise OperationRefused(env._("You may not read these records."))
    found = sorted((pair for model in models for pair in scored(env, model, text)), key=lambda pair: -pair[0])
    if kind == "assignee":
        found = assignable(env, found)
    record = chosen(found)
    if record:
        return {"found": {**described(record), "id": record.id}}
    nearest = closest(found)
    choices = [record for _value, record in [*nearest, *(pair for pair in found if pair not in nearest)]][:SUGGESTIONS]
    if len(choices) == 1:
        asking = question(QUESTION_YES_NO, env._("Did you mean %s?", choices[0].display_name), records=choices)
    elif choices:
        asking = question(QUESTION_RECORDS, env._("I couldn't find %s. Did you mean:", text), records=choices)
    else:
        asking = not_found(env, kind, text)
    return asked(
        asking, FIND_NOTE, text=text, choices=[{**described(record), "suggested_id": record.id} for record in choices]
    )
