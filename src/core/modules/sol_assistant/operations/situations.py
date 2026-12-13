"""The operation that finds what a person can do in an exceptional situation, from the situation guides."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services import situations
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    "situation.find",
    "Find what the person can do in an exceptional situation they describe, such as a priority order with no slot "
    "left, a rejected result, a machine that broke down or a payment not received. Pass their words, and the record "
    "they name when there is one, or a situation's id from an earlier answer. Answers the best situation with when it "
    "applies, what MediLab already does by itself, its ways out split into those the person may take and those "
    "someone else decides, what is not allowed and who decides, and the other situations that may fit. It answers "
    "no situation when none fits.",
    {
        "type": "object",
        "properties": {
            "words": {"type": "string", "description": "The situation as the person wrote it"},
            "situation": {"type": "string", "enum": sorted(situations.situation_index())},
            "model": {"type": "string", "description": "The document type of the record the person names"},
            "record_id": {"type": "integer"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY_ALWAYS,
    label=_lt("Looking up what can be done"),
    done_label=_lt("Looked up what can be done"),
)
def find_situation(env, arguments):
    model, record_id = arguments.get("model"), arguments.get("record_id")
    if bool(model) != bool(record_id):
        raise OperationRefused(env._("Pass the record's document type and its id together."))
    if model:
        if model not in env:
            raise OperationRefused(env._("There is no document type %s.", model))
        find_readable(env, model, record_id)
    chosen = arguments.get("situation")
    if chosen:
        if not situations.concerns(env, situations.situation_index()[chosen]):
            raise OperationRefused(env._("This situation is not one of your work."))
        found = [situations.situation_index()[chosen]]
    elif arguments.get("words"):
        found = situations.find(env, arguments["words"], model=model)
    else:
        raise OperationRefused(env._("Pass the person's words or a situation."))
    if not found:
        return {"situation": None, "also": []}
    return {
        "situation": situations.situation_text(env, found[0]["id"]),
        "also": [{"id": other["id"], "title": other["title"]} for other in found[1:]],
    }
