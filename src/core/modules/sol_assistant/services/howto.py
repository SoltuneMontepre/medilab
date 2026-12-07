"""The how-to catalogue: for each document type and board, what people ask to do there in their words, where it is
done and when, read once from the module's files. Only the document types of the installed modules are given."""

import functools
import json
import math
import re
import unicodedata

from odoo.addons.sol_assistant.constants.guide import INDEX_FILE, LEFT_OUT_MODULES
from odoo.addons.sol_assistant.constants.screens import (
    HOWTO_COMMON_WORDS,
    HOWTO_FOLDER,
    HOWTO_MATCH,
    HOWTO_REMOVE_WORDS,
)
from odoo.addons.sol_assistant.services.guide.index import read
from odoo.addons.sol_assistant.services.guide.keywords import Words
from odoo.addons.sol_assistant.services.lookup import fold
from odoo.addons.sol_assistant.services.screens import action_screen


@functools.cache
def howto_index():
    return json.loads(read(HOWTO_FOLDER, INDEX_FILE))


@functools.cache
def _document(file):
    return json.loads(read(HOWTO_FOLDER, file))


def installed(env):
    """The index's document types whose module is installed and not left out, in its order."""
    modules = set(env.registry._init_modules).difference(LEFT_OUT_MODULES)
    return [item for item in howto_index()["document_types"] if item["module"] in modules]


def document(env, document_type):
    """The catalogue of one document type or board, by its id, or None when it is unknown or its module is not
    installed. Its entries of a module that is not installed are left out."""
    item = next((item for item in installed(env) if item["id"] == document_type), None)
    if item is None:
        return None
    found = _document(item["file"])
    modules = set(env.registry._init_modules)
    entries = [entry for entry in found["entries"] if entry.get("module", found["module"]) in modules]
    return {**found, "entries": entries}


def of_model(env, model):
    """The catalogue of a document type by its model, or None."""
    item = next((item for item in installed(env) if item["model"] == model), None)
    return document(env, item["id"]) if item else None


def board_screen(env, document_type):
    """The hand-written screen of a board, with its menu path as the person sees it in their language, or None when
    it is not a board or no menu of theirs opens it."""
    found = document(env, document_type)
    if not found or not found.get("screen"):
        return None
    screen = action_screen(env, found["screen"]["action"])
    return {**found["screen"], **screen} if screen else None


def phrasings(entry):
    return [*entry["phrasings"]["en"], *entry["phrasings"]["vi"]]


def _words(folded):
    return {word for word in re.findall(r"\w+", folded) if word not in HOWTO_COMMON_WORDS}


def match(found, text):
    """The entry of a catalogue that a request means, or None, and the catalogue's words found in the request. Each
    word weighs more the fewer entries use it, so that the document type's own name decides little. An entry scores
    the harmonic mean of how much of its closest phrasing the request has and how much of the request its phrasings
    have. A request to delete, remove or cancel matches only an entry whose phrasings ask the same, and none rather
    than the nearest other. A capitalised word after the first is a name, such as Huy, and never asks that."""
    entries = [(entry, [_words(fold(phrasing)) for phrasing in phrasings(entry)]) for entry in found["entries"]]
    used = {}
    for _entry, worded in entries:
        for word in set().union(*worded):
            used[word] = used.get(word, 0) + 1
    weight = {word: math.log(1 + len(entries) / count) for word, count in used.items()}
    asked = _words(Words(text).folded) & used.keys()
    removing = _removes(text)
    best, best_score = None, 0.0
    for entry, worded in entries:
        if removing and not any(_removes(phrasing) for phrasing in phrasings(entry)):
            continue
        score = _score(worded, asked, weight)
        if score > best_score:
            best, best_score = entry, score
    return (best if best_score >= HOWTO_MATCH else None), sorted(asked)


def _removes(text):
    """Whether the text asks to delete, remove or cancel, by its words with their marks and without its names."""
    written = unicodedata.normalize("NFC", _without_names(text).lower())
    return bool(set(re.findall(r"\w+", written)) & HOWTO_REMOVE_WORDS)


def _without_names(text):
    """The request without the capitalised words after its first, which name people, records and products."""
    words = re.findall(r"\w+", text or "")
    return " ".join(words[:1] + [word for word in words[1:] if not word[:1].isupper()])


def _score(worded, asked, weight):
    def weighed(words):
        return sum(weight[word] for word in words)

    meant = weighed(asked & set().union(*worded)) / weighed(asked) if asked else 0.0
    covered = max((weighed(phrasing & asked) / weighed(phrasing) for phrasing in worded if phrasing), default=0.0)
    return 2 * covered * meant / (covered + meant) if covered and meant else 0.0
