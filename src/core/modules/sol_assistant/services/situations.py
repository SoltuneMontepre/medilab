"""The situation guides: what a person can do in an exceptional situation, such as a priority order with no slot left.
The index is read once; a guide is read when a lookup answers with it. A person is given only the situations of the
installed modules, of the areas they work on and of their profiles, and the ways out are split into those their
profiles may take and those someone else decides."""

import functools
import json
import re

from odoo.addons.sol_assistant.constants.guide import INDEX_FILE, LEFT_OUT_MODULES, LEFT_OUT_SOURCES
from odoo.addons.sol_assistant.constants.situations import (
    ALSO_ACTS_AS,
    CATEGORY_BONUS,
    MODULE_SHARED,
    PART_WAYS_OUT,
    PARTS,
    RECORD_BONUS,
    ROLE_ANY,
    SITUATION_MIN_SCORE,
    SITUATIONS_FOLDER,
    SITUATIONS_FOUND,
    WAY_CONSEQUENCE,
    WAY_NEEDS,
    WAY_WHO,
)
from odoo.addons.sol_assistant.services.guide.index import read
from odoo.addons.sol_assistant.services.guide.keywords import Words
from odoo.addons.sol_assistant.services.guide.selection import candidates, may_read, person_profiles
from odoo.addons.sol_assistant.services.operations import installed

WAY = re.compile(r"^\d+\. \*\*(?P<label>.+?)\*\*\s*(?P<text>.*)$", re.S)


@functools.cache
def situation_index():
    """The situations by id, in the index's order, without those of a module the assistant leaves out or drawn from
    its documents."""
    return {
        situation["id"]: situation
        for situation in json.loads(read(SITUATIONS_FOLDER, INDEX_FILE))["situations"]
        if situation["module"] not in LEFT_OUT_MODULES
        and not any(source.startswith(LEFT_OUT_SOURCES) for source in situation["sources"])
    }


@functools.cache
def situation_parts(file):
    """A guide's parts by key: the text of each, and the ways out as their lines."""
    text = read(SITUATIONS_FOLDER, file)
    body = text.rsplit("\nSource:", 1)[0]
    parts = {}
    for chunk in re.split(r"^## ", body, flags=re.M)[1:]:
        heading, _, content = chunk.partition("\n")
        key = PARTS.get(heading.strip())
        if key == PART_WAYS_OUT:
            parts[key] = [line.strip() for line in re.split(r"\n(?=\d+\. )", content.strip())]
        elif key:
            parts[key] = content.strip()
    return parts


def split_way(line):
    """A way out of a guide as what it is, who takes it, its consequence and what it needs first."""
    match = WAY.match(line)
    label, text = (match["label"].rstrip("."), match["text"]) if match else ("", line)
    # A space before the text, so that a way out without a description still starts with its marker.
    text = f" {text}"
    fields = {}
    for name, marker in (("needs_first", WAY_NEEDS), ("consequence", WAY_CONSEQUENCE), ("who", WAY_WHO)):
        text, _, value = text.rpartition(f" {marker} ") if f" {marker} " in text else (text, "", "")
        fields[name] = value.strip().rstrip(".")
    return label, {"what": text.strip(), **fields}


def acting_profiles(env):
    """The person's profiles with those they also act as."""
    profiles = person_profiles(env)
    return set(profiles).union(*(ALSO_ACTS_AS.get(profile, ()) for profile in profiles))


def concerns(env, situation, profiles=None):
    """Whether a situation is one the person may be in: its module is installed, it is in an area they work on and
    about a document type they may read, and it concerns one of their profiles, or they have none."""
    profiles = acting_profiles(env) if profiles is None else profiles
    return (
        (situation["module"] == MODULE_SHARED or installed(situation["module"])(env))
        and situation["category"] in candidates(env)
        and may_read(env, situation)
        and (not profiles or bool(profiles & set(situation["roles"])))
    )


def find(env, words, categories=None, model=None):
    """The situations that best match the person's words, best first, at most SITUATIONS_FOUND. A situation about the
    document type of the record they name, or in one of the `categories` of their conversation, scores more."""
    # Imported here: the operations import this service, and help.find scores help topics the same way.
    from odoo.addons.sol_assistant.operations.guide import score  # ruff: ignore[import-outside-top-level]

    text = Words(words)
    profiles = acting_profiles(env)
    scored = []
    for situation in situation_index().values():
        if not concerns(env, situation, profiles):
            continue
        found = score(situation, text)
        if found < SITUATION_MIN_SCORE:
            continue
        found += RECORD_BONUS if model and model in situation["document_types"] else 0
        found += CATEGORY_BONUS if categories and situation["category"] in categories else 0
        scored.append((found, situation))
    scored.sort(key=lambda pair: -pair[0])
    return [situation for _found, situation in scored[:SITUATIONS_FOUND]]


def ways_out(env, situation_id):
    """The ways out of a situation in the guide's order, split into those the person's profiles may take and those
    someone else decides, each with its id, label, what it is, who takes it, its consequence, what it needs first and
    the profiles that may take it."""
    situation = situation_index()[situation_id]
    profiles = acting_profiles(env)
    lines = situation_parts(situation["file"]).get(PART_WAYS_OUT, [])
    by_label = dict(map(split_way, lines))
    yours, others = [], []
    for way in situation["ways_out"]:
        detail = by_label.get(way["label"].rstrip("."), {"what": "", "consequence": "", "needs_first": ""})
        entry = {
            "id": way["id"],
            "label": way["label"],
            "what": detail["what"],
            "who": detail.get("who") or way["who"],
            "consequence": detail["consequence"],
            "needs_first": detail["needs_first"],
            "roles": way["roles"],
        }
        mine = ROLE_ANY in way["roles"] or bool(profiles & set(way["roles"]))
        (yours if mine else others).append(entry)
    return {"yours": yours, "others": others}


def situation_text(env, situation_id):
    """A situation as the person is given it: its title, its parts other than the ways out, the ways out split by who
    takes them, and the documents it was written from."""
    situation = situation_index()[situation_id]
    parts = situation_parts(situation["file"])
    return {
        "id": situation_id,
        "title": situation["title"],
        **{key: value for key, value in parts.items() if key != PART_WAYS_OUT},
        PART_WAYS_OUT: ways_out(env, situation_id),
        "sources": situation["sources"],
    }
