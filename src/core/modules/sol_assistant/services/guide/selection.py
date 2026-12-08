"""Which areas of the guide a conversation is given, with their parts and their operations: those the person's profiles
start it with, then those a turn points to, by the records its message names, the areas Understand chose for it, or
the words of its message when Understand gave none, and the operations of its recent turns. A conversation keeps its areas, so the start of what the model is given stays the same; past
the guide's budget, the oldest the turn does not point to are left out."""

import logging
from dataclasses import dataclass, field

from odoo.addons.sol_assistant.constants.guide import (
    CATEGORY_ALWAYS,
    DEFAULT_CATEGORIES,
    DEFAULT_GUIDE_BUDGET,
    GUIDE_BUDGET_PARAMETER,
)
from odoo.addons.sol_assistant.services.guide.index import categories, parts_of, profiles, role_part
from odoo.addons.sol_assistant.services.guide.keywords import Words
from odoo.addons.sol_assistant.services.operations import declared_operations, installed
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON

_logger = logging.getLogger(__name__)

# Why an area is given, as the log keeps it.
WHY_KEPT = "kept"
WHY_PROFILE = "profile"
WHY_RECORD = "record"
WHY_OPERATION = "operation"
WHY_WORDS = "words"
WHY_UNDERSTOOD = "understood"
WHY_ASKED = "asked"
# How many areas the words of a message add at most: those with the most keywords in it.
WORD_AREAS = 2


@dataclass
class Selection:
    """The areas a conversation is given, oldest first, the person's profiles, and why each area is given."""

    categories: list
    profiles: list
    reasons: dict = field(default_factory=dict)

    def add(self, category, why):
        if category not in self.categories:
            self.categories.append(category)
            self.reasons[category] = why

    def role_parts(self):
        return sorted(filter(None, (role_part(profile) for profile in self.profiles)), key=lambda part: part["id"])

    def area_parts(self):
        """The parts of the areas, by id, so that the same areas give the same text."""
        chosen = {part["id"]: part for category in self.categories for part in parts_of(category)}
        return [chosen[part_id] for part_id in sorted(chosen)]

    def log(self):
        """Keep the parts given and why, with their tokens; never the message."""
        given = [f"{part['id']} ({part['tokens']}, role)" for part in self.role_parts()] + [
            f"{part['id']} ({part['tokens']}, {self.reasons.get(part['category'], WHY_KEPT)})"
            for part in self.area_parts()
        ]
        tokens = sum(part["tokens"] for part in [*self.role_parts(), *self.area_parts()])
        _logger.info("Assistant guide: %s tokens of parts: %s", tokens, ", ".join(given) or "none")


def tokens_of(category):
    return sum(part["tokens"] for part in parts_of(category))


def may_read(env, part):
    """Whether the person may read one of the document types a part is about, or it is about none."""
    models = [model for model in part.get("document_types", ()) if model in env]
    return not part.get("document_types") or any(env[model].has_access("read") for model in models)


def candidates(env):
    """The areas whose module is installed and of which the person may read a document type, in the index's order."""
    found = []
    for category in categories().values():
        area_parts = parts_of(category["id"])
        if installed(category["module"])(env) and (not area_parts or any(may_read(env, part) for part in area_parts)):
            found.append(category["id"])
    return found


def person_profiles(env):
    """The profiles of the person's roles, in the order of their roles."""
    # sudo: the person's own roles and their permissions, which only the administrator reads.
    person = env[MODEL_PERSON].sudo().search([("user_id", "=", env.uid)], limit=1)
    found = []
    for role in person.role_ids:
        profile = role._assistant_profile()
        if profile and profile not in found:
            found.append(profile)
    return found


def budget(env):
    # sudo: a system parameter, which only the administrator reads.
    return env["ir.config_parameter"].sudo().get_int(GUIDE_BUDGET_PARAMETER, DEFAULT_GUIDE_BUDGET)


def pointed(models, operations, text, understood=None):
    """The areas a turn points to, strongest first: the records its message names, the areas Understand chose, the
    operations of its recent turns, and the words of its message when Understand chose none."""
    found = []
    for model in models:
        found += [
            (part["category"], WHY_RECORD)
            for category in categories()
            for part in parts_of(category)
            if model in part.get("document_types", ())
        ]
    found += [(category, WHY_UNDERSTOOD) for category in understood or ()]
    declared = declared_operations()
    found += [
        (declared[name].category, WHY_OPERATION)
        for name in operations
        if name in declared and declared[name].category != CATEGORY_ALWAYS
    ]
    if understood is not None:
        return found
    words = Words(text)
    counts = {}
    for category in categories():
        for part in parts_of(category):
            counts[category] = counts.get(category, 0) + len(words.found(part.get("keywords", ())))
    best = sorted((category for category, count in counts.items() if count), key=lambda category: -counts[category])
    found += [(category, WHY_WORDS) for category in best[:WORD_AREAS]]
    return found


def select(env, kept, models=(), operations=(), text="", understood=None):
    """The areas a turn is given: the conversation's `kept` areas and those the turn points to, with the areas
    Understand chose, `understood`, in place of the words of `text`, and at its start those of the person's profiles
    within the budget left; past the budget, the oldest the turn does not point to go, those
    of the person's profiles last, from the end of their order."""
    allowed = candidates(env)
    selection = Selection([], person_profiles(env))
    limit = budget(env)
    own = [
        category for profile in selection.profiles for category in profiles()[profile]["default_categories"]
    ] or list(DEFAULT_CATEGORIES)
    for category in kept or ():
        if category in allowed:
            selection.add(category, WHY_KEPT)
    starts = not selection.categories
    used = set()
    for category, why in pointed(models, operations, text, understood):
        if category in allowed:
            used.add(category)
            selection.add(category, why)
    if starts:
        for category in own:
            fits = sum(map(tokens_of, selection.categories)) + tokens_of(category) <= limit
            if category in allowed and fits:
                selection.add(category, WHY_PROFILE)

    def last_out(category):
        return (True, -own.index(category)) if category in own else (False, 0)

    for category in sorted(selection.categories, key=last_out):
        if sum(map(tokens_of, selection.categories)) <= limit:
            break
        if category not in used and tokens_of(category):
            selection.categories.remove(category)
    return selection
