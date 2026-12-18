"""Results interrupted by a machine's breakdown or lost calibration: the ones waiting for the person's assessment, and
the assessment itself, made by the result form's buttons. Who may assess is MediLab's rule, read at run time."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.sample_tests import CATEGORY, test_of
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

_lt = LazyTranslate(__name__)

# The result form's button for each assessment.
ASSESSMENTS = {
    "usable": "action_assess_usable",
    "retest": "action_assess_retest",
    "more_sample": "action_assess_more_sample",
}
WAITING = [("is_interrupted", "=", True), ("status", "=", STATE_NONE)]

# The model methods and fields these operations rely on.
USES = [
    *(
        (MODEL_TEST_RESULT, name)
        for name in (
            *ASSESSMENTS.values(),
            "is_interrupted",
            "status",
            "can_assess_interruption",
            "interruption_assessment",
            "sample_test_id",
        )
    ),
]


def row(result):
    return {
        "id": result.id,
        "result": result.display_name,
        "sample_test_id": result.sample_test_id.id,
        "sample_test": result.sample_test_id.display_name,
        "assessment": selection_label(result, "interruption_assessment", result.interruption_assessment) or "",
    }


@assistant_operation(
    "result.interrupted",
    "List the results interrupted by a machine's breakdown or lost calibration that the person may assess and that "
    "are not sent yet, with the assessment each has so far. Returns at most 50 with the count of all.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Reading interrupted results"),
    done_label=_lt("Read interrupted results"),
    records=lambda env, arguments, data: [listed(env, MODEL_TEST_RESULT, data["results"])],
    category=CATEGORY,
)
def interrupted_results(env, arguments):
    found = env[MODEL_TEST_RESULT].search(WAITING).filtered("can_assess_interruption")
    return {"count": len(found), "results": [row(result) for result in found[:LIST_LIMIT]]}


def result_to_assess(env, arguments):
    """The sample test's interrupted result not sent yet, which the person may assess."""
    test = test_of(env, arguments["sample_test_id"])
    result = env[MODEL_TEST_RESULT].search([("sample_test_id", "=", test.id), *WAITING], limit=1)
    if not result:
        raise OperationRefused(env._("%s has no interrupted result waiting to be assessed.", test.display_name))
    if not result.can_assess_interruption:
        raise OperationRefused(
            env._(
                "Only the head of the department that tested %s assesses it, while it is interrupted and not sent.",
                result.display_name,
            )
        )
    return result


def assess_summary(env, arguments):
    result = result_to_assess(env, arguments)
    return fields_summary(
        result,
        [
            change(
                env._("Assessment"),
                selection_label(result, "interruption_assessment", result.interruption_assessment) or "",
                selection_label(result, "interruption_assessment", arguments["assessment"]),
            ),
        ],
    )


@assistant_operation(
    "result.assess_interruption",
    "Assess a result interrupted by a machine's breakdown or lost calibration, not sent yet, as the result form's "
    "buttons do: its data is usable, so the tester sends it for approval; it needs a retest, a new result with a new "
    "booking; or it needs more sample. Who may assess is MediLab's rule; a refusal says who.",
    {
        "type": "object",
        "properties": {
            "sample_test_id": {"type": "integer", "description": "The sample test's id, from result.interrupted"},
            "assessment": {"type": "string", "enum": list(ASSESSMENTS)},
        },
        "required": ["sample_test_id", "assessment"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=assess_summary,
    label=_lt("Assessing an interrupted result"),
    done_label=_lt("Assessed an interrupted result"),
    records=lambda env, arguments, data: [env[MODEL_TEST_RESULT].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "%(result)s is assessed: %(assessment)s.", result=data["result"], assessment=data["assessment"]
    ),
    category=CATEGORY,
)
def assess_interruption(env, arguments):
    result = result_to_assess(env, arguments)
    getattr(result, ASSESSMENTS[arguments["assessment"]])()
    return row(result)
