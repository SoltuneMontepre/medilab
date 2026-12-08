"""The indexes of the application guide and of the help topics, read once from the module's files. A file is read
only when an index names it."""

import functools
import json
import re
from pathlib import Path

from odoo.addons.sol_assistant.constants.guide import (
    GUIDE_FOLDER,
    HELP_FOLDER,
    INDEX_FILE,
    LEFT_OUT_MODULES,
    LEFT_OUT_SOURCES,
    LEFT_OUT_WORDS,
)

MODULE = Path(__file__).resolve().parents[2]
LEFT_OUT_LINE = re.compile(rf"\b(?:{'|'.join(map(re.escape, LEFT_OUT_WORDS))})\b", re.IGNORECASE)


def read(folder, file):
    """A file of the module, without the lines that name a module the assistant leaves out."""
    text = (MODULE / folder / file).read_text(encoding="utf-8")
    return "\n".join(line for line in text.splitlines() if not LEFT_OUT_LINE.search(line)).strip()


@functools.cache
def guide_index():
    """The guide's index, without the categories and parts of the modules the assistant leaves out."""
    index = json.loads((MODULE / GUIDE_FOLDER / INDEX_FILE).read_text(encoding="utf-8"))
    for key in ("categories", "parts"):
        index[key] = [item for item in index[key] if item.get("module") not in LEFT_OUT_MODULES]
    return index


@functools.cache
def help_index():
    """The help topics, without those of the modules the assistant leaves out or drawn from their documents."""
    index = json.loads((MODULE / HELP_FOLDER / INDEX_FILE).read_text(encoding="utf-8"))
    index["topics"] = [
        topic
        for topic in index["topics"]
        if topic.get("module") not in LEFT_OUT_MODULES
        and not any(source.startswith(LEFT_OUT_SOURCES) for source in topic.get("sources", ()))
    ]
    return index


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
