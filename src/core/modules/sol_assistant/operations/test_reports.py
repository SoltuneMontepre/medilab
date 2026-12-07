"""Reading test reports as their screens show them: the reports waiting for the person's signature, one report with
its printed results and why its PDF is not ready, and the reports whose in-person or postal delivery waits for sample
delivery staff. Nobody edits a report, so nothing here changes one."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_JOB_ITEM, MODEL_SAMPLE, MODEL_TEST_REPORT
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
            "description": "The test report's id, from test_report.waiting, test_report.to_deliver or record.find",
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
    (MODEL_SAMPLE, "_customer_visible"),
    (MODEL_JOB_ITEM, "item_key"),
    (MODEL_JOB_ITEM, "status"),
]


def report_of(env, report_id):
    return find_readable(env, MODEL_TEST_REPORT, report_id)


def listed_reports(env, arguments, data):
    return [env[MODEL_TEST_REPORT].browse([row["id"] for row in data["reports"]])]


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
    "One test report as its form shows it: number, test request, version, language, status, its signing state "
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
    detail = {**report._mobile_detail(), "signing": signing_state(report)}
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
