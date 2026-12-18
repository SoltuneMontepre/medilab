"""Reading test reports as their screens show them: the reports waiting for the person's signature, the reports of one
order or test request, one report with its printed results and why its PDF is not ready, and the reports whose
in-person or postal delivery waits for sample delivery staff. Each report names its test request and order the same
way, and says what it still needs before it is issued. Nobody edits a report, so nothing here changes one."""

from odoo.tools.sql import escape_psql
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_ORDER
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.next_steps import chip, signer_steps
from odoo.addons.sol_assistant.operations.orders import works_with_orders
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_laboratory.constants.approvals import STATE_APPROVED, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_JOB_ITEM,
    MODEL_SAMPLE,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.signing import DIGITAL_SIGNING_JOB
from odoo.addons.sol_laboratory.models.testing.test_report import ISSUED_STATUSES
from odoo.addons.sol_laboratory.models.testing.test_report_issue import PENDING_SIGNING
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime

CATEGORY = "signing"
REPORT_ARGUMENTS = {
    "type": "object",
    "properties": {
        "report_id": {
            "type": "integer",
            "description": "The test report's id, from test_report.list, test_report.waiting or "
            "test_report.to_deliver",
        }
    },
    "required": ["report_id"],
    "additionalProperties": False,
}
# The statuses of a digital signing that MediLab still retries by itself; a failed one gave up until someone retries it.
RETRYING_STATUSES = ("pending", "running")
# Where a report approved by its last signer stands while its digitally signed PDF is not stored.
SIGNING_RETRYING = "retrying"
SIGNING_STOPPED = "stopped"
# The reports of Reports to Deliver: issued, with their PDF stored, and their delivery started.
TO_DELIVER = [("status", "=", "issued"), ("attachment_id", "!=", False), ("delivery_started_at", "!=", False)]

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_TEST_REPORT, "_mobile_waiting"),
    (MODEL_TEST_REPORT, "_mobile_values"),
    (MODEL_TEST_REPORT, "_mobile_detail"),
    (MODEL_TEST_REPORT, "_pdf_blocked"),
    (MODEL_TEST_REPORT, "_has_permission"),
    (MODEL_TEST_REPORT, "_digital_signing_key"),
    (MODEL_TEST_REPORT, "status"),
    (MODEL_TEST_REPORT, "attachment_id"),
    (MODEL_TEST_REPORT, "delivery_started_at"),
    (MODEL_TEST_REPORT, "delivery_stage"),
    (MODEL_TEST_REPORT, "delivery_method"),
    (MODEL_TEST_REPORT, "recipient_id"),
    (MODEL_TEST_REPORT, "pickup_at"),
    (MODEL_TEST_REPORT, "waiting_days"),
    (MODEL_TEST_REPORT, "delivery_late"),
    (MODEL_TEST_REPORT, "delivery_started_by_id"),
    (MODEL_TEST_REPORT, "posting_by_id"),
    (MODEL_TEST_REPORT, "delivered_at"),
    (MODEL_TEST_REPORT, "received_by_name"),
    (MODEL_TEST_REPORT, "can_start_delivery"),
    (MODEL_TEST_REPORT, "can_record_delivery"),
    (MODEL_TEST_REPORT, "_results_approved"),
    (MODEL_TEST_REPORT, "_candidate"),
    (MODEL_TEST_REPORT, "_digital_signing_enabled"),
    (MODEL_TEST_REPORT, "result_ids"),
    (MODEL_TEST_REQUEST, "code"),
    (MODEL_ORDER, "test_request_id"),
    (MODEL_SAMPLE, "_customer_visible"),
    (MODEL_JOB_ITEM, "item_key"),
    (MODEL_JOB_ITEM, "status"),
]


def report_of(env, report_id):
    return find_readable(env, MODEL_TEST_REPORT, report_id)


def listed_reports(env, arguments, data):
    """The listed reports, then the test requests and orders they belong to, so each shows as a chip."""
    reports = env[MODEL_TEST_REPORT].browse([row["id"] for row in data["reports"]])
    requests = reports.sudo().request_id.with_env(env)
    requests |= env[MODEL_TEST_REQUEST].browse([row["id"] for row in data.get("test_requests", []) if row.get("id")])
    found = [reports, requests]
    if works_with_orders(env):
        found.append(env[MODEL_ORDER].search([("test_request_id", "in", requests.ids)]))
    return found


def parents_of(env, report):
    """The test request and the order the report belongs to, each as the same chip, or None when the person may not
    open it."""
    request = report.sudo().request_id
    order = None
    if request and works_with_orders(env):
        order = env[MODEL_ORDER].sudo().search([("test_request_id", "=", request.id)], limit=1)
    return {
        "test_request": chip(env, request) if request else None,
        "order": chip(env, order) if order else None,
    }


def results_needed(env, report):
    """The printed results not approved yet, one step for each department that has some: those still to send, then
    those waiting for approval."""
    request = report.sudo().request_id
    results = report.sudo().result_ids.filtered(lambda result: result.status != STATE_APPROVED)
    requested = results.filtered(lambda result: result.status == STATE_REQUESTED)
    steps = []
    for waiting, label in (
        (requested, env._("Approve %(count)s results of %(request)s")),
        (results - requested, env._("Enter and send %(count)s results of %(request)s")),
    ):
        by_department = {}
        for result in waiting:
            by_department.setdefault(result._approval_department(), []).append(result)
        for department, of_department in by_department.items():
            who = department.with_context(lang=env.lang).name or ""
            if waiting is requested:
                # Who approves them is the level of their signing chain they wait for.
                signer = signer_steps(env, [(of_department[0], "")])
                who = signer[0]["who"] if signer else who
            steps.append(
                {
                    "label": label % {"count": len(of_department), "request": request.code},
                    "who": who,
                    "record": chip(env, request),
                }
            )
    return steps


def issue_needs(env, report):
    """What the report still needs before it is issued, read from the report: its results approved, its PDF prepared,
    the signatures of its chain, and its digital signature. Empty once it is issued."""
    state = signing_state(report)
    name = report.display_name
    if state["issued"]:
        return []
    if report.status == PENDING_SIGNING:
        if state["digital_signing"] == SIGNING_RETRYING:
            label = env._("Digital signature of %s, retried by itself", name)
            return [{"label": label, "who": "MediLab", "record": None}]
        return [
            {
                "label": env._("Retry the digital signature of %s, or turn to the administrator", name),
                "who": env._("Anyone who can open the report"),
                "record": chip(env, report),
            }
        ]
    steps = [] if report.sudo()._results_approved() else results_needed(env, report)
    blocked = report._pdf_blocked() if report.status == "draft" else None
    if not steps and report.status == "draft" and not report.sudo()._candidate() and not blocked:
        steps.append({"label": env._("Prepare the PDF of %s", name), "who": "MediLab", "record": None})
    steps += signer_steps(env, [(report, env._("Review the PDF of %s and sign it", name))])
    if report.sudo()._digital_signing_enabled():
        steps.append({"label": env._("Digital signature of %s", name), "who": "MediLab", "record": None})
    return steps


def report_rows(env, reports):
    """The reports as Medilab Mobile lists them, each with its test request and order as chips, its signing state and
    what it still needs before it is issued."""
    return [
        {**values, **parents_of(env, report), "signing": signing_state(report), "needs": issue_needs(env, report)}
        for report, values in zip(reports, reports._mobile_values(), strict=True)
    ]


def digital_signing_of(report):
    """Whether MediLab still retries the digital signing of a report approved by its last signer, or gave up until
    someone retries it; None for a report not waiting for its signed PDF. Read from the signing job's item, as the
    report's own Pending Digital Signing state is."""
    if report.status != PENDING_SIGNING:
        return None
    item = (
        report.env[MODEL_JOB_ITEM]
        .sudo()
        .search(
            [("job_id.key", "=", DIGITAL_SIGNING_JOB), ("item_key", "=", report.sudo()._digital_signing_key())],
            order="id desc",
            limit=1,
        )
    )
    return SIGNING_RETRYING if item.status in RETRYING_STATUSES else SIGNING_STOPPED


def signing_state(report):
    """Where the report's signing stands, from its own status: approved and waiting for its digitally signed PDF is
    never issued until its PDF is stored."""
    return {
        "status": report.status,
        "status_label": selection_label(report, "status", report.status),
        "approved": report.status == PENDING_SIGNING or report.status in ISSUED_STATUSES,
        "issued": report.status in ISSUED_STATUSES,
        "digital_signing": digital_signing_of(report),
    }


def delivery_of(report):
    """Where the issued report's delivery stands, as its Delivery tab shows it; times are the laboratory's own."""
    return {
        "delivery_stage": report.delivery_stage or None,
        "delivery_stage_label": selection_label(report, "delivery_stage", report.delivery_stage)
        if report.delivery_stage
        else "",
        "delivery_method": selection_label(report, "delivery_method", report.delivery_method)
        if report.delivery_method
        else "",
        "recipient": report.sudo().recipient_id.display_name or "",
        "pickup_at": api_datetime(report.pickup_at),
        "waiting_days": report.waiting_days,
        "late": report.delivery_late,
        "started_by": report.sudo().delivery_started_by_id.name or "",
        "posting_claimed_by": report.posting_by_id.name or "",
        "delivered_at": api_datetime(report.delivered_at),
        "received_by": report.received_by_name or "",
        "can_start_delivery": report.can_start_delivery,
        "can_record_delivery": report.can_record_delivery,
    }


@assistant_operation(
    "test_report.waiting",
    "The test reports waiting for the person's signature, oldest first: number, test request and order, version, "
    "language, status, signing state and what each still needs before it is issued. Returns at most 50 reports with "
    "the count of all. For the reports of one order or test request, use test_report.list.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Finding the reports waiting for your signature"),
    done_label=_lt("Found the reports waiting for your signature"),
    records=listed_reports,
    category=CATEGORY,
)
def waiting_reports(env, arguments):
    waiting = env[MODEL_TEST_REPORT]._mobile_waiting()
    return {"count": len(waiting), "reports": report_rows(env, waiting[:LIST_LIMIT])}


def requests_of_code(env, code):
    """The test requests a code names: the request with that code, or the one created from the order with that number.
    Found through sudo only to know which reports to search; the reports are then searched as the person."""
    value = escape_psql(code.strip())
    domain = ["|", ("code", "=ilike", value), ("order_number", "=ilike", value)]
    requests = env[MODEL_TEST_REQUEST].sudo().search(domain)
    if MODEL_ORDER in env:
        requests |= env[MODEL_ORDER].sudo().search([("name", "=ilike", value)]).test_request_id
    return requests


@assistant_operation(
    "test_report.list",
    "The test reports of one order or one test request, and of no other, newest version first: number, test request "
    "and order, version, language, status, signing state, and what each still needs before it is issued and who does "
    "it. For an order's or a request's report, call this with the order's number or the request's code as the person "
    "gave it; do not look the order or the request up first. A draft or signing report is not ready and not issued: "
    "say what it still needs. With no report, the request is not completed yet: give its status. An order's Result "
    "Ready means its results are approved and paid, not that its report is issued.",
    {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "The order's number, such as S00004, or the test request's code, such as YC.26.12.0075",
            },
        },
        "required": ["code"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Finding the reports of an order or test request"),
    done_label=_lt("Found the reports of an order or test request"),
    available=lambda env: env[MODEL_TEST_REPORT]._has_permission("read"),
    records=listed_reports,
    category=CATEGORY,
)
def list_reports(env, arguments):
    requests = requests_of_code(env, arguments["code"])
    if not requests:
        raise OperationRefused(env._("No order or test request %s was found.", arguments["code"]))
    found = env[MODEL_TEST_REPORT].search([("request_id", "in", requests.ids)], order="version desc, id desc")
    readable = requests.with_env(env)._filtered_access("read")
    return {
        "count": len(found),
        "reports": report_rows(env, found[:LIST_LIMIT]),
        "test_requests": [
            {**(chip(env, request) or {}), "status": selection_label(request, "status", request.status)}
            for request in readable
        ],
    }


@assistant_operation(
    "test_report.read",
    "One test report as its form shows it: number, test request and order, version, language, status, what it "
    "still needs before it is issued and who does it, its signing state "
    "(approved, issued, and while its digitally signed PDF is not stored whether MediLab still retries the digital "
    "signing by itself or stopped; a report waiting for it is not issued), the prepared PDF waiting for review and "
    "why none can be prepared, the reason it was rejected, the printed results with who entered each, its delivery "
    "for those who see the customer, and what the person may do with it now. The PDF itself is reviewed on the "
    "report.",
    REPORT_ARGUMENTS,
    TIER_READ,
    label=_lt("Reading a test report"),
    done_label=_lt("Read a test report"),
    records=lambda env, arguments, data: [env[MODEL_TEST_REPORT].browse(arguments["report_id"])],
    category=CATEGORY,
)
def read_report(env, arguments):
    report = report_of(env, arguments["report_id"])
    detail = {
        **report._mobile_detail(),
        **parents_of(env, report),
        "signing": signing_state(report),
        "needs": issue_needs(env, report),
    }
    if not detail["candidate_id"] and report.status == "draft":
        detail["pdf_blocked"] = report._pdf_blocked() or ""
    if env[MODEL_SAMPLE]._customer_visible():
        detail["delivery"] = delivery_of(report)
    return detail


@assistant_operation(
    "test_report.to_deliver",
    "The issued reports whose in-person or postal delivery was started and is not recorded yet, as Reports to Deliver "
    "lists them, oldest first: number, customer, method, recipient, pickup appointment, days waiting, who claimed the "
    "posting task and whether the person may record the delivery now. Returns at most 50 reports with the count of "
    "all.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Finding the reports to deliver"),
    done_label=_lt("Found the reports to deliver"),
    available=lambda env: env[MODEL_TEST_REPORT]._has_permission("deliver"),
    records=listed_reports,
    category=CATEGORY,
)
def reports_to_deliver(env, arguments):
    found = env[MODEL_TEST_REPORT].search(TO_DELIVER, order="delivery_started_at, id")
    shown = found[:LIST_LIMIT]
    rows = [{**row, **delivery_of(report)} for report, row in zip(shown, report_rows(env, shown), strict=True)]
    return {"count": len(found), "reports": rows}
