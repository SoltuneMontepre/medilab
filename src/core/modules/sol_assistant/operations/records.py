"""The assistant's finding of a record by the name or code the person wrote."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.lookup import LOOKUP_KINDS
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services import lookup
from odoo.addons.sol_assistant.services.operations import assistant_operation
from odoo.addons.sol_assistant.services.questions import question_records

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    "record.find",
    "Find the record a name or code the person wrote means, among those they may read; only for a name or a code, "
    "never for a description such as new, unclaimed, late or today. Look each name up once. Pass the text as they "
    "wrote it: it is matched without case, accents or typing slips. Answers found, the record meant, when one matches "
    "clearly; otherwise MediLab asks the person which record they mean, with the closest as choices, or whom they "
    "mean when none is close, and the turn ends. An assignee is a person or department the person may give a task to.",
    {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(LOOKUP_KINDS)},
            "text": {"type": "string", "description": "The name or code as the person wrote it"},
        },
        "required": ["kind", "text"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="always",
    label=_lt("Looking up records"),
    done_label=_lt("Looked up records"),
    records=lambda env, arguments, data: question_records(env, data),
)
def find_record(env, arguments):
    return lookup.find(env, arguments["kind"], arguments["text"])
