"""The operation that tells the person where on MediLab's screens they do what they asked, when the assistant cannot do
it for them: the screen to open, the place on it, and the steps."""

import logging

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.constants.screens import GUIDE_STEPS, REASON_NO_SCREEN, STEP_MENU
from odoo.addons.sol_assistant.services import howto, screens
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable

_lt = LazyTranslate(__name__)
_logger = logging.getLogger(__name__)


@assistant_operation(
    "guide.where",
    "Find where on MediLab's screens the person does something you cannot do for them, such as adding a note or "
    "signing a report: the screen and record to open, the tab and field or button there, and two to four steps in "
    "their language. Pass the document type, the record when there is one, and what they want in their words. "
    "`found` is false when no how-to matches: then only the screen is given. `reachable` is false with a `reason` "
    "when they cannot do it now: no_screen, hidden, not_now, read_only or unknown.",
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
    entry, words = howto.match(found, arguments["words"])
    if entry is None:
        _logger.info("Assistant how-to not found for %s, words: %s", document_type, ", ".join(words))
        return _screen_only(env, found, record)
    target = entry["target"]
    if model:
        located = screens.locate(env, model, target, record)
    else:
        located = screens.locate_screen(env, target.get("action") or found["screen"]["action"], target.get("name", ""))
    return _guide(env, entry, located, record)


def _guide(env, entry, located, record):
    focus = located["focus"]
    steps = located["steps"]
    if len(steps) > GUIDE_STEPS:
        steps = [step for step in steps if step["kind"] != STEP_MENU]
    return {
        "found": True,
        "how_to": entry["id"],
        "subject": _subject(env, entry),
        "result": entry["result"],
        "who": entry["conditions"].get("who", ""),
        "reachable": located["reachable"],
        "reason": located["reason"],
        "action": focus["action"],
        "url": focus["url"],
        "record": _record(record),
        "tab": focus["tab"],
        "field": focus["field"],
        "button": focus["button"],
        "place": focus["place"],
        "steps": steps[:GUIDE_STEPS],
    }


def _screen_only(env, found, record):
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
        "who": "",
        "reachable": bool(screen),
        "reason": "" if screen else REASON_NO_SCREEN,
        "action": screen["action"] if screen else "",
        "url": url,
        "record": _record(record),
        "tab": None,
        "field": None,
        "button": None,
        "place": "",
        "steps": [],
    }


def _subject(env, entry):
    """What the person wants to do, as the entry's first phrasing in their language."""
    language = "vi" if (env.lang or "").startswith("vi") else "en"
    return entry["phrasings"][language][0]


def _record(record):
    return {"model": record._name, "id": record.id, "name": record.display_name} if record else None
