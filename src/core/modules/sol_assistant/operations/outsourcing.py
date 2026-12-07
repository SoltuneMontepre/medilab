"""The assistant's outsourcing of a sample test, through the Outsource the Test dialog: a suggestion accepted, a
waiting or assigned test sent straight away with the person's reason, or an outsourced test no dispatch holds moved
to another subcontractor. The subcontracted way and the reason are the person's, never chosen or written for them."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.dispatches import CATEGORY
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_OUTSOURCE,
    MODEL_SUBCONTRACT_DISPATCH,
)

OUTSOURCEABLE_STATUSES = ("waiting", "assigned")

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_SAMPLE_TEST, name)
        for name in (
            "outsourcing_method_ids",
            "can_move_subcontractor",
            "outsourcing_suggested",
            "_tested_by_department_of",
            "subcontractor_id",
        )
    ),
    *((MODEL_SAMPLE_TEST_OUTSOURCE, name) for name in ("action_outsource", "parameter_method_id", "reason")),
]


def way_label(way):
    """A subcontracted way of testing as the dialog lists it, with its subcontractor."""
    return f"{way.display_name} ({way.subcontractor_id.display_name})"


def outsourcing(env, arguments):
    """The test, the subcontracted way it goes through and the reason, refused as the dialog refuses it: a person
    who may not edit the test, a test in testing, a test of another department sent without a suggestion, no reason
    for sending it straight away, or a way the test cannot go through."""
    test = find_readable(env, MODEL_SAMPLE_TEST, arguments["sample_test_id"])
    test._check_permission("edit")
    ways = test.outsourcing_method_ids
    if "parameter_method_id" in arguments:
        way = ways.filtered(lambda item: item.id == arguments["parameter_method_id"])
    else:
        way = ways if len(ways) == 1 else ways.browse()
    if not way:
        raise OperationRefused(
            env._(
                "Ask the person which subcontracted way %(test)s goes through: %(ways)s.",
                test=test.display_name,
                ways="; ".join(f"{item.id}: {way_label(item)}" for item in ways)
                or env._("none exists for its parameter and method"),
            )
        )
    reason = (arguments.get("reason") or "").strip()
    if test.can_move_subcontractor:
        return test, way, reason
    if test.status not in OUTSOURCEABLE_STATUSES:
        raise OperationRefused(
            env._(
                "%(test)s is %(status)s; only a waiting or assigned test is outsourced.",
                test=test.display_name,
                status=selection_label(test, "status", test.status),
            )
        )
    if not test.outsourcing_suggested or reason:
        if not reason:
            raise OperationRefused(
                env._(
                    "%s is not suggested for outsourcing; ask the person why it goes to a subcontractor now.",
                    test.display_name,
                )
            )
        if not test._tested_by_department_of(env[MODEL_PERSON]._current()):
            raise OperationRefused(
                env._("Only the department testing %s outsources it without a suggestion.", test.display_name)
            )
    return test, way, reason


def outsource_summary(env, arguments):
    test, way, reason = outsourcing(env, arguments)
    moving = test.can_move_subcontractor
    summary = fields_summary(
        test,
        [
            not moving
            and change(
                env._("Status"),
                selection_label(test, "status", test.status),
                selection_label(test, "status", "outsourced"),
            ),
            change(
                env._("Subcontractor"), moving and test.subcontractor_id.display_name, way.subcontractor_id.display_name
            ),
            change(env._("Way of testing"), "", way.display_name),
            reason and change(env._("Reason"), "", reason),
        ],
    )
    if moving:
        return with_warnings(summary, [env._("It joins that subcontractor's draft dispatch.")])
    return with_warnings(
        summary, [env._("Its testing task is cancelled and it joins the subcontractor's draft dispatch.")]
    )


@assistant_operation(
    "sample_test.outsource",
    "Send a sample test to a subcontractor, as Outsource the Test does: accept an outsourcing suggestion, send a "
    "waiting or assigned test of the person's department straight away with the reason the person gives, or move an "
    "outsourced test that no dispatch holds to another subcontractor. The test joins that subcontractor's draft "
    "dispatch. Name the subcontracted way when the test can go through several; never choose it or write the "
    "reason for the person.",
    {
        "type": "object",
        "properties": {
            "sample_test_id": {"type": "integer", "description": "The sample test's id"},
            "parameter_method_id": {
                "type": "integer",
                "description": "The id of the subcontracted way, among those MediLab lists for the test",
            },
            "reason": {"type": "string", "description": "Why it is outsourced now, without a suggestion"},
        },
        "required": ["sample_test_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=outsource_summary,
    label=_lt("Outsourcing a test"),
    done_label=_lt("Outsourced a test"),
    records=lambda env, arguments, data: [
        env[MODEL_SAMPLE_TEST].browse(data["id"]),
        env[MODEL_SUBCONTRACT_DISPATCH].browse(data["dispatch_id"]),
    ],
    confirmation=lambda env, arguments, data: env._(
        "%(test)s is outsourced to %(subcontractor)s and is in dispatch %(dispatch)s, a draft to complete and send.",
        test=data["name"],
        subcontractor=data["subcontractor"],
        dispatch=data["dispatch"],
    ),
)
def outsource_test(env, arguments):
    test, way, reason = outsourcing(env, arguments)
    opened = (
        env[MODEL_SAMPLE_TEST_OUTSOURCE]
        .create({"sample_test_id": test.id, "parameter_method_id": way.id, "reason": reason or False})
        .action_outsource()
    )
    dispatch = env[MODEL_SUBCONTRACT_DISPATCH].browse(opened["res_id"])
    return {
        "id": test.id,
        "name": test.display_name,
        "status": selection_label(test, "status", test.status),
        "subcontractor": way.subcontractor_id.display_name,
        "dispatch_id": dispatch.id,
        "dispatch": dispatch.code,
    }
