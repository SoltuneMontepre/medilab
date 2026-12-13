"""Reading change requests on signed results and reports: those waiting for the person's approval, those they raised,
and one request with its document, its new version, and the report request and result corrections it is joined to."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.sample_tests import me
from odoo.addons.sol_assistant.operations.test_reports import CATEGORY
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_laboratory.constants.approvals import (
    STATE_APPLIED,
    STATE_APPROVED,
    STATE_REJECTED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_CHANGE_REQUEST

STATUSES = (STATE_REQUESTED, STATE_APPROVED, STATE_REJECTED, STATE_APPLIED)
REQUEST_ARGUMENTS = {
    "type": "object",
    "properties": {
        "change_request_id": {
            "type": "integer",
            "description": "The change request's id, from change_request.waiting, change_request.list or record.find",
        }
    },
    "required": ["change_request_id"],
    "additionalProperties": False,
}

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_CHANGE_REQUEST, "_mobile_waiting"),
    (MODEL_CHANGE_REQUEST, "_mobile_values"),
    (MODEL_CHANGE_REQUEST, "_mobile_detail"),
    (MODEL_CHANGE_REQUEST, "report_change_request_id"),
    (MODEL_CHANGE_REQUEST, "result_change_request_ids"),
    (MODEL_CHANGE_REQUEST, "requested_by_id"),
    (MODEL_CHANGE_REQUEST, "status"),
]


def request_of(env, request_id):
    return find_readable(env, MODEL_CHANGE_REQUEST, request_id)


def listed_requests(env, arguments, data):
    return [env[MODEL_CHANGE_REQUEST].browse([row["id"] for row in data["change_requests"]])]


@assistant_operation(
    "change_request.waiting",
    "The change requests waiting for the person's approval, oldest first: code, the document, what to change, who "
    "asked and when, and the status. Returns at most 50 requests with the count of all.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Finding the change requests waiting for your approval"),
    done_label=_lt("Found the change requests waiting for your approval"),
    records=listed_requests,
    category=CATEGORY,
)
def waiting_change_requests(env, arguments):
    waiting = env[MODEL_CHANGE_REQUEST]._mobile_waiting()
    return {"count": len(waiting), "change_requests": waiting[:LIST_LIMIT]._mobile_values()}


@assistant_operation(
    "change_request.list",
    "The change requests the person raised, newest first, or with mine false all those they may read: code, the "
    "document, what to change, who asked and when, and the status. Optionally only one status. Returns at most 50 "
    "requests with the count of all.",
    {
        "type": "object",
        "properties": {
            "mine": {"type": "boolean", "description": "Only those the person raised; true when left out"},
            "status": {"type": "string", "enum": list(STATUSES), "description": "Only the requests in this status"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Finding change requests"),
    done_label=_lt("Found change requests"),
    records=listed_requests,
    category=CATEGORY,
)
def list_change_requests(env, arguments):
    domain = []
    if arguments.get("mine", True):
        domain.append(("requested_by_id", "=", me(env).id))
    if "status" in arguments:
        domain.append(("status", "=", arguments["status"]))
    found = env[MODEL_CHANGE_REQUEST].search(domain, order="create_date desc, id desc")
    return {"count": len(found), "change_requests": found[:LIST_LIMIT]._mobile_values()}


@assistant_operation(
    "change_request.read",
    "One change request as its form shows it: code, the document, what to change and why, who asked and when, the "
    "status, the reason it was rejected, the new version once applied, what the person may do with it now, and for a "
    "result's correction the report's change request it joined, or for a report's request the result corrections "
    "that joined it, each with its status.",
    REQUEST_ARGUMENTS,
    TIER_READ,
    label=_lt("Reading a change request"),
    done_label=_lt("Read a change request"),
    records=lambda env, arguments, data: [env[MODEL_CHANGE_REQUEST].browse(arguments["change_request_id"])],
    category=CATEGORY,
)
def read_change_request(env, arguments):
    request = request_of(env, arguments["change_request_id"])
    report_request = request.report_change_request_id._filtered_access("read")
    corrections = request.result_change_request_ids._filtered_access("read")
    return {
        **request._mobile_detail(),
        "report_change_request": report_request._mobile_values()[0] if report_request else None,
        "result_corrections": corrections.sorted("id")._mobile_values(),
    }
