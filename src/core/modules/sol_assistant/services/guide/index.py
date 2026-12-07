"""The indexes of the application guide and of the help topics, read once from the module's files. A file is read
only when an index names it."""

import functools
import json
from pathlib import Path

from odoo.addons.sol_assistant.constants.guide import GUIDE_FOLDER, HELP_FOLDER, INDEX_FILE

MODULE = Path(__file__).resolve().parents[2]


def read(folder, file):
    return (MODULE / folder / file).read_text(encoding="utf-8").strip()


@functools.cache
def guide_index():
    return json.loads(read(GUIDE_FOLDER, INDEX_FILE))


@functools.cache
def help_index():
    return json.loads(read(HELP_FOLDER, INDEX_FILE))


@functools.cache
def guide_text(file):
    return read(GUIDE_FOLDER, file)


@functools.cache
def help_text(file):
    return read(HELP_FOLDER, file)


def core():
    """The core of the guide, which every turn is given, and its tokens."""
    core = guide_index()["core"]
    return guide_text(core["file"]), core["tokens"]


def categories():
    """The categories of the operations, by id, in the index's order."""
    return {category["id"]: category for category in guide_index()["categories"]}


def profiles():
    return {profile["id"]: profile for profile in guide_index()["profiles"]}


def parts():
    """The guide's parts, by id: the parts of an area, with their category, and the role guides, with their profile."""
    return {part["id"]: part for part in guide_index()["parts"]}


def parts_of(category):
    return [part for part in guide_index()["parts"] if part["kind"] == "area" and part["category"] == category]


def role_part(profile):
    return next(
        (part for part in guide_index()["parts"] if part["kind"] == "role" and part["profile"] == profile), None
    )
