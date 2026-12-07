"""The assistant's reads of subcontract dispatches and the outsourcing schedule, as the dispatch's list and form
show them: where a dispatch is, who or which service carries it, when its results are expected and what still stops
it being sent. A test is named by its lab code and parameter, never by its customer, its order or a price."""

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.samples import visible
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_SUBCONTRACT_DISPATCH

CATEGORY = "planning"
DISPATCH_STATUSES = ("draft", "sent", "received", "cancelled")

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_SUBCONTRACT_DISPATCH, name)
        for name in (
            "subcontractor_id",
            "sent_date",
            "courier_id",
            "carried_by_me",
            "delivery_service",
            "tracking_number",
            "expected_date",
            "received_date",
            "send_refusal",
            "can_send",
            "can_hand_over",
            "can_report_failure",
            "failure_reason",
            "report_filename",
            "sample_test_ids",
        )
    ),
    *((MODEL_SAMPLE_TEST, name) for name in ("parameter_method_id", "parameter_id", "sample_id", "due_date")),
]

DISPATCH_ARGUMENT = {"type": "integer", "description": "The dispatch's id, from subcontract_dispatch.list"}


def dispatch_of(env, arguments):
    return find_readable(env, MODEL_SUBCONTRACT_DISPATCH, arguments["dispatch_id"])


def the_dispatch(env, arguments, data):
    return [env[MODEL_SUBCONTRACT_DISPATCH].browse(data["id"])]


def day(value):
    return fields.Date.to_string(value) if value else False


def overdue(dispatch):
    """Whether the results of a sent dispatch are past the day they were expected back."""
    today = fields.Date.context_today(dispatch)
    return dispatch.status == "sent" and bool(dispatch.expected_date) and dispatch.expected_date < today


def dispatch_row(dispatch):
    """A dispatch as the outsourcing schedule lists it."""
    return {
        "id": dispatch.id,
        "code": dispatch.code or "",
        "subcontractor": dispatch.subcontractor_id.display_name or "",
        "status": selection_label(dispatch, "status", dispatch.status),
        "sent_on": day(dispatch.sent_date),
        "carried_by": visible(lambda: dispatch.courier_id.name) or "",
        "carried_by_me": dispatch.carried_by_me,
        "delivery_service": dispatch.delivery_service or "",
        "tracking_number": dispatch.tracking_number or "",
        "expected_back_on": day(dispatch.expected_date),
        "overdue": overdue(dispatch),
        "tests": len(dispatch.sample_test_ids),
    }


def test_rows(dispatch):
    """The dispatch's sample tests the person may read, each by its lab code, sample type, parameter and method."""
    tests = visible(lambda: dispatch.sample_test_ids.sorted("id")._filtered_access("read")) or ()
    return [
        {
            "id": test.id,
            "code": test.sample_id.code or "",
            "sample_type": test.sample_id.sample_type_id.display_name or "",
            "parameter": test.parameter_id.display_name or "",
            "method": test.parameter_method_id.method_id.display_name or "",
            "status": selection_label(test, "status", test.status),
            "due": utc_time(test.due_date),
        }
        for test in tests
    ]


def dispatch_detail(dispatch):
    """One dispatch as its form shows it, with what the person may do with it now."""
    return {
        **dispatch_row(dispatch),
        "received_on": day(dispatch.received_date),
        "cannot_be_sent_yet": dispatch.send_refusal or "",
        "can_send": dispatch.can_send and dispatch._has_permission("edit"),
        "can_take_it": dispatch.can_hand_over,
        "can_report_failed_delivery": dispatch.can_report_failure,
        "failure_reason": dispatch.failure_reason or "",
        "note": dispatch.note or "",
        "subcontractor_report": visible(lambda: dispatch.report_filename) or "",
        "sample_tests": test_rows(dispatch),
    }


@assistant_operation(
    "subcontract_dispatch.list",
    "List the subcontract dispatches the person may read, as the outsourcing schedule shows them: the subcontractor, "
    "status, date sent, who or which delivery service carries it with its tracking number, and the date the results "
    "are expected back. Optionally only those of one status, those the person carries, or those overdue. Returns at "
    "most 50 with the count of all.",
    {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": list(DISPATCH_STATUSES)},
            "carried_by_me": {"type": "boolean", "description": "Only the dispatches the person takes"},
            "overdue": {"type": "boolean", "description": "Only sent dispatches past their expected date"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading subcontract dispatches"),
    done_label=_lt("Read subcontract dispatches"),
    records=lambda env, arguments, data: [listed(env, MODEL_SUBCONTRACT_DISPATCH, data["dispatches"])],
)
def list_dispatches(env, arguments):
    dispatches = env[MODEL_SUBCONTRACT_DISPATCH]
    domain = Domain.TRUE
    if "status" in arguments:
        domain &= Domain("status", "=", arguments["status"])
    if arguments.get("carried_by_me"):
        domain &= Domain("carried_by_me", "in", [True])
    if arguments.get("overdue"):
        domain &= Domain("status", "=", "sent") & Domain("expected_date", "<", fields.Date.context_today(dispatches))
    found = dispatches.search(domain, limit=LIST_LIMIT)
    return {"count": dispatches.search_count(domain), "dispatches": [dispatch_row(dispatch) for dispatch in found]}


@assistant_operation(
    "subcontract_dispatch.read",
    "Read one subcontract dispatch by its id: its subcontractor, status, dates, carrier or delivery service and "
    "tracking number, what still stops it being sent, why its delivery failed, whether the subcontractor's report is "
    "attached, each of its sample tests by lab code, sample type, parameter, method and due date, and what the "
    "person may do with it now.",
    {
        "type": "object",
        "properties": {"dispatch_id": DISPATCH_ARGUMENT},
        "required": ["dispatch_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category=CATEGORY,
    label=_lt("Reading a subcontract dispatch"),
    done_label=_lt("Read a subcontract dispatch"),
    records=lambda env, arguments, data: [
        *the_dispatch(env, arguments, data),
        listed(env, MODEL_SAMPLE_TEST, data["sample_tests"]),
    ],
)
def read_dispatch(env, arguments):
    return localized(env, dispatch_detail(dispatch_of(env, arguments)))
