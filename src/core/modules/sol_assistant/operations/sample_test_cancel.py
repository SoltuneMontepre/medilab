"""Cancelling a sample test that cannot be done, with the person's reason, through the method the Cancel button's
wizard calls: its testing task is cancelled, its own bookings end and the report leaves it out."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.sample_tests import CATEGORY, me, test_detail, test_of
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST
from odoo.addons.sol_laboratory.models.testing.sample_test import OPEN_STATUSES

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_SAMPLE_TEST, "action_cancel"),
    (MODEL_SAMPLE_TEST, "_cancels"),
    (MODEL_SAMPLE_TEST, "_check_permission"),
    (MODEL_SAMPLE_TEST, "status"),
]


def test_to_cancel(env, arguments):
    """The sample test and the reason, checked as cancelling checks them, so no card offers what would be refused."""
    test = test_of(env, arguments["sample_test_id"])
    reason = arguments["reason"].strip()
    if not reason:
        raise OperationRefused(env._("Give a reason for cancelling the test."))
    test._check_permission("edit")
    if test.status not in OPEN_STATUSES:
        raise OperationRefused(
            env._("Only a waiting, assigned or testing sample test can be cancelled: %s", test.display_name)
        )
    if not test._cancels(me(env)):
        raise OperationRefused(
            env._("Only the Lab Head or the department testing %s can cancel it.", test.display_name)
        )
    return test, reason


def cancel_summary(env, arguments):
    test, reason = test_to_cancel(env, arguments)
    return fields_summary(
        test,
        [
            change(
                env._("Status"),
                selection_label(test, "status", test.status),
                selection_label(test, "status", "cancelled"),
            ),
            change(env._("Reason"), "", reason),
        ],
    )


@assistant_operation(
    "sample_test.cancel",
    "Cancel a sample test that cannot be done, with the reason in the person's words, such as not enough sample left. "
    "Only a waiting, assigned or testing test is cancelled, by the Lab Head or the department testing it; its testing "
    "task is cancelled, its own bookings end and the report leaves it out. Find the test with sample_test.find first.",
    {
        "type": "object",
        "properties": {
            "sample_test_id": {"type": "integer", "description": "The sample test's id, from sample_test.find"},
            "reason": {"type": "string", "description": "Why the test is cancelled, as the person wrote it"},
        },
        "required": ["sample_test_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=cancel_summary,
    label=_lt("Cancelling a sample test"),
    done_label=_lt("Cancelled a sample test"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE_TEST].browse(arguments["sample_test_id"])],
    confirmation=lambda env, arguments, data: env._(
        "%s was cancelled.", env[MODEL_SAMPLE_TEST].browse(arguments["sample_test_id"]).display_name
    ),
    category=CATEGORY,
)
def cancel_sample_test(env, arguments):
    test, reason = test_to_cancel(env, arguments)
    test.action_cancel(reason)
    return test_detail(test)
