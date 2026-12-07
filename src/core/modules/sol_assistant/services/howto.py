"""The how-to catalogue: for each document type and board, what people ask to do there in their words, where it is
done and when, read once from the module's files. Only the document types of the installed modules are given."""

import functools
import json

from odoo.addons.sol_assistant.constants.guide import INDEX_FILE
from odoo.addons.sol_assistant.constants.screens import HOWTO_FOLDER
from odoo.addons.sol_assistant.services.guide.index import read
from odoo.addons.sol_assistant.services.screens import action_screen


@functools.cache
def howto_index():
    return json.loads(read(HOWTO_FOLDER, INDEX_FILE))


@functools.cache
def _document(file):
    return json.loads(read(HOWTO_FOLDER, file))


def installed(env):
    """The index's document types whose module is installed, in its order."""
    modules = set(env.registry._init_modules)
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
