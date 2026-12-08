"""The operation that tells an administrator which operations files are switched off because they did not load."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.guide import CATEGORY_ALWAYS
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation, skipped_files
from odoo.addons.sol_assistant.services.read_specs import administrator

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = []


@assistant_operation(
    "operation.list_switched_off",
    "List the assistant's operations files that are switched off because they did not load when MediLab started, "
    "each with the reason. Only for an administrator who asks what the assistant cannot do or why.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    category=CATEGORY_ALWAYS,
    available=administrator,
    label=_lt("Reading what is switched off"),
    done_label=_lt("Read what is switched off"),
)
def list_switched_off(env, arguments):
    return {"files": [{"file": path, "reason": reason} for path, reason in skipped_files().items()]}
