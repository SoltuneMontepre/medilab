"""Reading test reports as their screens show them: the reports waiting for the person's signature, one report with
its printed results and why its PDF is not ready, and the reports whose in-person or postal delivery waits for sample
delivery staff. Nobody edits a report, so nothing here changes one."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime

CATEGORY = "signing"
REPORT_ARGUMENTS = {
    "type": "object",
    "properties": {
        "report_id": {
            "type": "integer",
            "description": "The test report's id, from test_report.waiting, test_report.to_deliver or record.find",
        }
    },
    "required": ["report_id"],
    "additionalProperties": False,
}
# The reports of Reports to Deliver: issued, with their PDF stored, and their delivery started.
TO_DELIVER = [("status", "=", "issued"), ("attachment_id", "!=", False), ("delivery_started_at", "!=", False)]

_lt = LazyTranslate(__name__)


def report_of(env, report_id):
    return find_readable(env, MODEL_TEST_REPORT, report_id)


def listed_reports(env, arguments, data):
    return [env[MODEL_TEST_REPORT].browse([row["id"] for row in data["reports"]])]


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
    "The test reports waiting for the person's signature, oldest first: number, test request, version, language and "
    "status. Returns at most 50 reports with the count of all.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    label=_lt("Finding the reports waiting for your signature"),
    done_label=_lt("Found the reports waiting for your signature"),
    records=listed_reports,
    category=CATEGORY,
)
def waiting_reports(env, arguments):
    waiting = env[MODEL_TEST_REPORT]._mobile_waiting()
    return {"count": len(waiting), "reports": waiting[:LIST_LIMIT]._mobile_values()}


@assistant_operation(
    "test_report.read",
    "One test report as its form shows it: number, test request, version, language, status, whether it waits for its "
    "digital signature, the prepared PDF waiting for review and why none can be prepared, the reason it was rejected, "
    "the printed results with who entered each, its delivery for those who see the customer, and what the person may "
    "do with it now. The PDF itself is reviewed on the report.",
    REPORT_ARGUMENTS,
    TIER_READ,
    label=_lt("Reading a test report"),
    done_label=_lt("Read a test report"),
    records=lambda env, arguments, data: [env[MODEL_TEST_REPORT].browse(arguments["report_id"])],
    category=CATEGORY,
)
def read_report(env, arguments):
    report = report_of(env, arguments["report_id"])
    detail = report._mobile_detail()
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
    rows = [
        {**values, **delivery_of(report)}
        for report, values in zip(found[:LIST_LIMIT], found[:LIST_LIMIT]._mobile_values(), strict=True)
    ]
    return {"count": len(found), "reports": rows}
