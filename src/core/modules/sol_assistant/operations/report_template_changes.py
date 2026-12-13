"""The assistant's changes to a report template's versions, by the buttons of the version's form: make a previewed
draft available, start a new draft from an available version, and archive an available one. Editing and previewing a
template stay in ONLYOFFICE; an archived version is never restored."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.services.document_reads import find_any, row
from odoo.addons.sol_assistant.services.operations import assistant_operation
from odoo.addons.sol_assistant.services.read_specs import MASTER_DATA
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_REPORT_TEMPLATE_VERSION
from odoo.addons.sol_laboratory.constants.report_templates import ARCHIVED, AVAILABLE

_lt = LazyTranslate(__name__)

VERSION_FIELDS = ("template_id", "number", "language", "state", "made_available_at")
VERSION_ID = {
    "type": "object",
    "properties": {"version_id": {"type": "integer", "description": "The template version's id"}},
    "required": ["version_id"],
    "additionalProperties": False,
}

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_REPORT_TEMPLATE_VERSION, name)
        for name in (
            "template_id",
            "number",
            "language",
            "state",
            "made_available_at",
            "_has_permission",
            "action_make_available",
            "action_new_draft",
            "action_archive",
        )
    ),
]


def may(action):
    return lambda env: env[MODEL_REPORT_TEMPLATE_VERSION]._has_permission(action)


def state_summary(env, arguments, after):
    version = find_any(env, MODEL_REPORT_TEMPLATE_VERSION, arguments["version_id"])
    return fields_summary(
        version,
        [
            change(
                env._("Status"),
                selection_label(version, "state", version.state),
                selection_label(version, "state", after),
            )
        ],
    )


def draft_summary(env, arguments):
    version = find_any(env, MODEL_REPORT_TEMPLATE_VERSION, arguments["version_id"])
    return fields_summary(version.template_id, [change(env._("New draft from version"), "", str(version.number))])


def version_answer(version):
    return row(version, VERSION_FIELDS, True)


def chip_of(env, arguments, data):
    return [env[MODEL_REPORT_TEMPLATE_VERSION].browse(data["id"])]


@assistant_operation(
    "report_template_version.make_available",
    "Make a draft template version available, so new reports of its language use it: refused unless its bindings are "
    "complete, its editors finished saving and its last save was previewed.",
    VERSION_ID,
    TIER_CONFIRM,
    category=MASTER_DATA,
    summary=lambda env, arguments: state_summary(env, arguments, AVAILABLE),
    label=_lt("Making a template version available"),
    done_label=_lt("Made a template version available"),
    available=may("edit"),
    records=chip_of,
    confirmation=lambda env, arguments, data: env._("Template version %s is available.", data["name"]),
)
def make_available(env, arguments):
    version = find_any(env, MODEL_REPORT_TEMPLATE_VERSION, arguments["version_id"])
    version.action_make_available()
    return version_answer(version)


@assistant_operation(
    "report_template_version.new_draft",
    "Start a new draft version of a template from one of its available versions; refused while the template already "
    "has a draft.",
    VERSION_ID,
    TIER_CONFIRM,
    category=MASTER_DATA,
    summary=draft_summary,
    label=_lt("Starting a template draft"),
    done_label=_lt("Started a template draft"),
    available=may("create"),
    records=chip_of,
    confirmation=lambda env, arguments, data: env._("Draft %s was started.", data["name"]),
)
def new_draft(env, arguments):
    version = find_any(env, MODEL_REPORT_TEMPLATE_VERSION, arguments["version_id"])
    action = version.action_new_draft()
    return version_answer(env[MODEL_REPORT_TEMPLATE_VERSION].browse(action["res_id"]))


@assistant_operation(
    "report_template_version.archive",
    "Archive an available template version so new reports no longer use it; reports already using it keep it. An "
    "archived version is never restored: a new version is started instead.",
    VERSION_ID,
    TIER_CONFIRM,
    category=MASTER_DATA,
    summary=lambda env, arguments: state_summary(env, arguments, ARCHIVED),
    label=_lt("Archiving a template version"),
    done_label=_lt("Archived a template version"),
    available=may("archive"),
    records=chip_of,
    confirmation=lambda env, arguments, data: env._("Template version %s was archived.", data["name"]),
)
def archive_version(env, arguments):
    version = find_any(env, MODEL_REPORT_TEMPLATE_VERSION, arguments["version_id"])
    version.action_archive()
    return version_answer(version)
