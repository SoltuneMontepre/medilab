"""The head of department's side of a result: the results waiting for their signature, one result read before
approving it, and approving it, which only opens the result's own signing dialog. A result is shown exactly as MediLab
holds it and never reshaped; rejecting it stays on the result."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ, TIER_SIGN
from odoo.addons.sol_assistant.operations.sample_tests import CATEGORY
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.signing import signing_step
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label, warning
from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

RESULT_ARGUMENTS = {
    "type": "object",
    "properties": {
        "result_id": {
            "type": "integer",
            "description": "The result's id, from result.waiting or the result of sample_test.read",
        }
    },
    "required": ["result_id"],
    "additionalProperties": False,
}

_lt = LazyTranslate(__name__)


def result_of(env, result_id):
    return find_readable(env, MODEL_TEST_RESULT, result_id)


def the_result(env, arguments, data):
    return [env[MODEL_TEST_RESULT].browse(arguments["result_id"])]


@assistant_operation(
    "result.waiting",
    "The results waiting for the person's approval, oldest first, as Medilab Mobile lists them: the sample's lab code, "
    "the parameter, the value with its unit, who entered it and when, and whether it was sent with a warning. Returns "
    "at most 50 results with the count of all.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Finding the results waiting for your approval"),
    done_label=_lt("Found the results waiting for your approval"),
    records=lambda env, arguments, data: [env[MODEL_TEST_RESULT].browse([row["id"] for row in data["results"]])],
    category=CATEGORY,
)
def waiting_results(env, arguments):
    waiting = env[MODEL_TEST_RESULT]._mobile_waiting()
    return {"count": len(waiting), "results": waiting[:LIST_LIMIT]._mobile_values()}


@assistant_operation(
    "result.read",
    "One result as its form shows it to approve: the value as entered with its unit and decimals, the way of testing, "
    "the regulation limit, the conclusion, the warnings it was sent with, who entered it, its status, the reason it "
    "was rejected and what the person may do with it now (edit, sign, reject).",
    RESULT_ARGUMENTS,
    TIER_READ,
    label=_lt("Reading a result"),
    done_label=_lt("Read a result"),
    records=the_result,
    category=CATEGORY,
)
def read_result(env, arguments):
    return result_of(env, arguments["result_id"])._mobile_detail()


def result_to_approve(env, arguments):
    """The result, checked as its Approve button checks it before the signing code is asked."""
    result = result_of(env, arguments["result_id"])
    name = result.sample_test_id.display_name
    if result.status != STATE_REQUESTED:
        raise OperationRefused(env._("The result of %s does not wait for approval.", name))
    result._check_signable()
    if not result._mobile_actions()["sign"]:
        raise OperationRefused(env._("You may not approve the result of %s.", name))
    if result.conclusion == "pass" and not result.value_text and result._outside_limits():
        raise OperationRefused(env._("%s is outside the regulation limit, so it cannot pass.", result._shown_value()))
    return result


def approve_summary(env, arguments):
    result = result_to_approve(env, arguments)
    summary = fields_summary(
        result,
        [
            change(env._("Sample test"), "", result.sample_test_id.display_name),
            change(env._("Result"), "", result._mobile_value()),
            result.conclusion
            and change(env._("Conclusion"), "", selection_label(result, "conclusion", result.conclusion)),
            change(env._("Entered by"), "", result.sudo().entered_by_id.name or ""),
        ],
    )
    warnings = [warning(text, True) for text in (result.check_warning or "").splitlines() if text.strip()]
    return {**summary, "warnings": warnings}


def approved(env, arguments, data):
    result = env[MODEL_TEST_RESULT].browse(data["id"])
    if result.status != STATE_REQUESTED:
        return env._("The result of %s was approved.", result.sample_test_id.display_name)
    return env._("Sign the result of %s in its signing dialog to approve it.", result.sample_test_id.display_name)


@assistant_operation(
    "result.approve",
    "Approve one result waiting for the person's approval. It is signed: MediLab checks it and opens the result's "
    "signing dialog, where the person reads its warnings and signs. Find the result with result.waiting or "
    "sample_test.read first. Rejecting a result is done on the result, not here.",
    RESULT_ARGUMENTS,
    TIER_SIGN,
    summary=approve_summary,
    label=_lt("Approving a result"),
    done_label=_lt("Approved a result"),
    records=the_result,
    confirmation=approved,
    category=CATEGORY,
)
def approve_result(env, arguments):
    return signing_step(env, result_to_approve(env, arguments))
