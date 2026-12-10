"""The operation that tells the person where on MediLab's screens they do what they asked, when the assistant cannot do
it for them: the screen to open, the place on it, and the steps."""

import logging

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.constants.records import STATUS_FIELDS
from odoo.addons.sol_assistant.constants.screens import GUIDE_STEPS, REASON_NO_SCREEN, STEP_MENU
from odoo.addons.sol_assistant.services import howto, screens
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import chip

_lt = LazyTranslate(__name__)
_logger = logging.getLogger(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    "guide.where",
    "Find where on MediLab's screens the person does something you cannot do for them, such as adding a note or "
    "signing a report: the screen and record to open, the tab and field or button there, and two to four steps in "
    "their language. Pass the document type, the record when there is one, and what they want in their words. "
    "`found` is false when no how-to matches: then only the screen is given. `reachable` is false with a `reason` "
    "when they cannot do it now: no_screen, hidden, not_now, read_only or unknown. When what can be done depends on "
    "the record's state, as for deleting, `instead` says what applies in the record's `state` and `operation` names "
    "the operation that does it, when there is one; without a record `by_state` lists each state's. `opens_record` is "
    "false when the place is on another screen than the record's.",
    {
        "type": "object",
        "properties": {
            "document_type": {"type": "string", "enum": [item["id"] for item in howto.howto_index()["document_types"]]},
            "record_id": {"type": "integer", "description": "The record's id, from record.find, when there is one"},
            "words": {"type": "string", "description": "What the person wants to do, as they wrote it"},
        },
        "required": ["document_type", "words"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY_ALWAYS,
    label=_lt("Finding where it is done"),
    done_label=_lt("Found where it is done"),
)
def where(env, arguments):
    document_type = arguments["document_type"]
    found = howto.document(env, document_type)
    if found is None:
        raise OperationRefused(env._("This document type is not used in this database."))
    model = found["model"]
    record = None
    if "record_id" in arguments:
        if not model:
            raise OperationRefused(env._("A board has no record: leave the record out."))
        record = find_readable(env, model, arguments["record_id"])
    noun = _noun(env, found)
    entry, words = howto.match(found, arguments["words"])
    if entry is None:
        _logger.info("Assistant how-to not found for %s, words: %s", document_type, ", ".join(words))
        return _screen_only(env, found, record, noun)
    state, state_label = _state(found, record)
    branch = next((branch for branch in entry.get("by_state", ()) if state in branch["states"]), None)
    target = (branch or {}).get("target") or entry["target"]
    if model:
        located = screens.locate(env, model, target, record, noun)
    else:
        located = screens.locate_screen(env, target.get("action") or found["screen"]["action"], target.get("name", ""))
    return _guide(env, entry, located, record, noun, branch, state_label)


def _guide(env, entry, located, record, noun, branch, state_label):
    focus = located["focus"]
    steps = located["steps"]
    if len(steps) > GUIDE_STEPS:
        steps = [step for step in steps if step["kind"] != STEP_MENU]
    shown = _record(record, noun)
    return {
        "found": True,
        "how_to": entry["id"],
        "subject": _subject(env, entry),
        "result": entry["result"],
        "state": state_label if branch else "",
        "instead": branch["instead"][_language(env)] if branch else "",
        "operation": branch.get("operation", "") if branch else entry.get("operation", ""),
        "by_state": [] if record else [_said(env, branch) for branch in entry.get("by_state", ())],
        "who": entry["conditions"].get("who", ""),
        "reachable": located["reachable"],
        "reason": located["reason"],
        "action": focus["action"],
        "url": focus["url"],
        "record": shown,
        "opens_record": focus["record"] is not None,
        "tab": focus["tab"],
        "field": focus["field"],
        "button": focus["button"],
        "place": focus["place"],
        "steps": steps[:GUIDE_STEPS],
    }


def _screen_only(env, found, record, noun):
    """The screen of the record or of the document type, without steps, when no how-to matches."""
    if found["model"]:
        screen = screens.screen_of(env, found["model"])
    else:
        screen = howto.board_screen(env, found["document_type"])
    url = ""
    if screen:
        url = f"{screen['url']}/{record.id}" if record else screen["url"]
    return {
        "found": False,
        "how_to": "",
        "subject": screen["name"] if screen else "",
        "result": "",
        "state": "",
        "instead": "",
        "operation": "",
        "by_state": [],
        "who": "",
        "reachable": bool(screen),
        "reason": "" if screen else REASON_NO_SCREEN,
        "action": screen["action"] if screen else "",
        "url": url,
        "record": _record(record, noun),
        "opens_record": record is not None and bool(screen),
        "tab": None,
        "field": None,
        "button": None,
        "place": "",
        "steps": [],
    }


def _language(env):
    return "vi" if (env.lang or "").startswith("vi") else "en"


def _subject(env, entry):
    """What the person wants to do, as the entry's first phrasing in their language, as a title."""
    phrasing = entry["phrasings"][_language(env)][0]
    return phrasing[:1].upper() + phrasing[1:]


def _state(found, record):
    """The record's status and its label in the person's language, from the field the catalogue names, such as an
    order's order_status, or the record's status or state; None and empty without a record or a status.

    Example: a draft payment gives ("draft", "Draft")."""
    if record is None:
        return None, ""
    name = found.get("status_field") or next((name for name in STATUS_FIELDS if name in record._fields), None)
    if name is None:
        return None, ""
    field = record._fields[name]
    return record[name], field.convert_to_export(record[name], record) or ""


def _said(env, branch):
    return {
        "states": branch["states"],
        "instead": branch["instead"][_language(env)],
        "operation": branch.get("operation", ""),
    }


def _noun(env, found):
    """The document type in plain words in the person's language, such as "payment", or empty for a board."""
    return (found.get("subject") or {}).get(_language(env), "")


def _record(record, noun):
    """The record as its chip, its type in the catalogue's plain words when it has them, so the panel's button reads
    Open the payment and never the record's display name.

    Example: a draft payment gives {"model": "account.payment", "id": 7, "type": "Payment", "code": "", ...}."""
    if not record:
        return None
    shown = chip(record)
    if noun:
        shown["type"] = noun[:1].upper() + noun[1:]
    return shown
