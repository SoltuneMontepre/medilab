"""Delivering an issued test report, through the wizards of its Start Delivery and Record Delivery buttons: Sales, or
without E-commerce the staff who deliver reports, start it by e-mail, in person or by post; sample delivery staff
record who collected a report or when one was posted. Each reaches the customer, so the person always confirms the
card; the recipient, the address, the receiver and the times are taken as the person gave them."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_ORDER
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.orders import label, works_with_orders
from odoo.addons.sol_assistant.operations.sample_tests import local_utc
from odoo.addons.sol_assistant.operations.test_reports import CATEGORY, delivery_of, report_of
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_RES_PARTNER,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_DELIVER,
    MODEL_TEST_REPORT_DELIVERY_START,
)

METHODS = ("email", "in_person", "post")

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_ORDER, "_current_report"),
    (MODEL_ORDER, "partner_id"),
    (MODEL_TEST_REPORT, "_check_start_delivery"),
    (MODEL_TEST_REPORT, "_start_delivery_refusal"),
    (MODEL_TEST_REPORT, "_check_deliverable"),
    (MODEL_TEST_REPORT, "_check_permission"),
    (MODEL_TEST_REPORT, "can_record_delivery"),
    (MODEL_TEST_REPORT, "delivery_method"),
    (MODEL_TEST_REPORT, "delivery_started_at"),
    (MODEL_TEST_REPORT, "request_id"),
    (MODEL_TEST_REPORT, "status"),
    (MODEL_TEST_REPORT_DELIVERY_START, "action_start"),
    (MODEL_TEST_REPORT_DELIVERY_START, "report_id"),
    (MODEL_TEST_REPORT_DELIVERY_START, "delivery_method"),
    (MODEL_TEST_REPORT_DELIVERY_START, "recipient_id"),
    (MODEL_TEST_REPORT_DELIVERY_START, "postal_address"),
    (MODEL_TEST_REPORT_DELIVERY_START, "pickup_at"),
    (MODEL_TEST_REPORT_DELIVER, "action_confirm"),
    (MODEL_TEST_REPORT_DELIVER, "report_id"),
    (MODEL_TEST_REPORT_DELIVER, "received_by_name"),
    (MODEL_TEST_REPORT_DELIVER, "delivered_at"),
    (MODEL_RES_PARTNER, "email_bounced"),
]


def may_deliver(env):
    return env[MODEL_TEST_REPORT]._has_permission("deliver")


def report_to_start(env, arguments):
    """The issued report: an order's current report, as the order's Start Delivery reaches it, or a report by id."""
    if "order_id" in arguments:
        if not works_with_orders(env):
            raise OperationRefused(env._("Orders are not used in this database."))
        order = find_readable(env, MODEL_ORDER, arguments["order_id"])
        report = order._current_report()
        if not report:
            raise OperationRefused(env._("Order %s has no issued report to deliver.", order.name))
        return report.with_env(env)
    if "report_id" in arguments:
        return report_of(env, arguments["report_id"])
    raise OperationRefused(env._("Name the order or the report whose delivery starts."))


def recipient_of(env, report, recipient_id):
    """The recipient, among the customer and its contacts, as the wizard offers them."""
    customer = report.sudo().request_id.customer_id.partner_id.commercial_partner_id
    recipient = env[MODEL_RES_PARTNER].browse(recipient_id).exists()
    if not recipient or not (recipient.sudo() == customer or recipient.sudo().parent_id == customer):
        raise OperationRefused(
            env._("Choose the recipient among %s and its contacts.", customer.display_name or env._("the customer"))
        )
    return recipient


def start_values(env, arguments):
    """The report and the wizard's values, checked as starting the delivery checks them, so no card offers what would
    be refused."""
    report = report_to_start(env, arguments)
    report._check_start_delivery()
    refusal = report._start_delivery_refusal()
    if refusal:
        raise OperationRefused(refusal)
    method = arguments["method"]
    recipient = recipient_of(env, report, arguments["recipient_id"])
    if method == "email" and (not recipient.email or recipient.email_bounced):
        raise OperationRefused(env._("%s has no email address to send the report to.", recipient.display_name))
    address = (arguments.get("postal_address") or "").strip()
    if method == "post" and not address:
        raise OperationRefused(env._("Give the postal address the report is sent to."))
    pickup = False
    if method == "in_person" and arguments.get("pickup_at"):
        pickup = local_utc(env, arguments["pickup_at"], env._("The pickup appointment"))
    values = {
        "report_id": report.id,
        "delivery_method": method,
        "recipient_id": recipient.id,
        "postal_address": address if method == "post" else False,
        "pickup_at": pickup,
    }
    return report, recipient, values


def start_summary(env, arguments):
    report, recipient, values = start_values(env, arguments)
    wizard = env[MODEL_TEST_REPORT_DELIVERY_START]
    method = values["delivery_method"]
    return fields_summary(
        report,
        [
            change(env._("Method"), "", selection_label(wizard, "delivery_method", method)),
            change(env._("Recipient"), "", recipient.display_name),
            method == "email" and change(env._("Email"), "", recipient.email),
            method == "post" and change(env._("Postal address"), "", values["postal_address"]),
            values["pickup_at"] and change(env._("Pickup appointment"), "", spoken_time(env, values["pickup_at"])),
        ],
    )


def started(env, arguments, data):
    report = env[MODEL_TEST_REPORT].browse(data["id"]).sudo()
    if arguments["method"] == "email":
        return env._("Report %s is e-mailed to its recipient and marked sent.", report.code)
    if arguments["method"] == "post":
        return env._("The posting task of report %s waits in the queue of sample delivery staff.", report.code)
    return env._("Report %s waits for the customer to collect it at the laboratory.", report.code)


def delivered_report(env, data):
    return env[MODEL_TEST_REPORT].browse(data["id"])


@assistant_operation(
    "test_report.start_delivery",
    "Start the delivery of an issued test report, of an order or by the report's id: by e-mail, which sends the PDF at "
    "once and marks it sent; in person, with the pickup appointment when the customer agreed one; or by post, to the "
    "address the person gives, which gives sample delivery staff a posting task. The recipient is the customer or one "
    "of its contacts, as the person named them. Ask for what the person did not say; never fill it in.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer", "description": "The order whose report is delivered"},
            "report_id": {"type": "integer", "description": "The report, when there is no order"},
            "method": {"type": "string", "enum": list(METHODS), "description": "How the report reaches the recipient"},
            "recipient_id": {"type": "integer", "description": "The customer or one of its contacts, from record.find"},
            "postal_address": {"type": "string", "description": "For post: the address as the person wrote it"},
            "pickup_at": {
                "type": "string",
                "description": "In person: the pickup appointment, YYYY-MM-DD HH:MM in the person's time zone, only "
                "when one was agreed",
            },
        },
        "required": ["method", "recipient_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=start_summary,
    label=_lt("Starting a report delivery"),
    done_label=_lt("Started a report delivery"),
    available=lambda env: works_with_orders(env) or may_deliver(env),
    records=lambda env, arguments, data: [delivered_report(env, data)],
    confirmation=started,
    category=CATEGORY,
)
def start_delivery(env, arguments):
    report, _recipient, values = start_values(env, arguments)
    env[MODEL_TEST_REPORT_DELIVERY_START].create(values).action_start()
    # As the order's Report Delivery tab reads it: Sales may not read the report itself.
    shown = report.sudo()
    return {
        "id": report.id,
        "code": shown.code or "",
        "delivery_stage": label(shown, "delivery_stage"),
    }


def record_values(env, arguments):
    """The report and the wizard's values, checked as recording the delivery checks them."""
    report = report_of(env, arguments["report_id"])
    report._check_permission("deliver")
    if not report.can_record_delivery:
        if report.delivery_method == "post" and report.delivery_started_at and report.status == "issued":
            raise OperationRefused(
                env._(
                    "Only the staff member who claimed the posting task of %s records its delivery.",
                    report.display_name,
                )
            )
        raise OperationRefused(env._("The delivery of %s cannot be recorded now.", report.display_name))
    report._check_deliverable()
    receiver = (arguments.get("received_by") or "").strip()
    if not receiver:
        raise OperationRefused(env._("Enter who received %s.", report.code))
    values = {"report_id": report.id, "received_by_name": receiver}
    if arguments.get("delivered_at"):
        values["delivered_at"] = local_utc(env, arguments["delivered_at"], env._("When it was delivered"))
    return report, values


def record_summary(env, arguments):
    report, values = record_values(env, arguments)
    return fields_summary(
        report,
        [
            change(env._("Method"), "", selection_label(report, "delivery_method", report.delivery_method)),
            change(env._("Receiver"), "", values["received_by_name"]),
            change(
                env._("Delivered at"),
                "",
                spoken_time(env, values["delivered_at"]) if "delivered_at" in values else env._("Now"),
            ),
            change(
                env._("Status"),
                selection_label(report, "status", report.status),
                selection_label(report, "status", "delivered"),
            ),
        ],
    )


@assistant_operation(
    "test_report.record_delivery",
    "Record the delivery of an issued report whose in-person or postal delivery was started: who collected it, or the "
    "addressee of a posted one, and when, as the person said; leave the time out for now. A postal delivery is "
    "recorded by who claimed its posting task. Find the report with test_report.to_deliver first.",
    {
        "type": "object",
        "properties": {
            "report_id": {"type": "integer", "description": "The report, from test_report.to_deliver"},
            "received_by": {
                "type": "string",
                "description": "Who collected the report, or the addressee of a posted one, as the person wrote it",
            },
            "delivered_at": {
                "type": "string",
                "description": "When it was handed over or posted, YYYY-MM-DD HH:MM in the person's time zone; leave "
                "it out for now",
            },
        },
        "required": ["report_id", "received_by"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=record_summary,
    label=_lt("Recording a report delivery"),
    done_label=_lt("Recorded a report delivery"),
    available=may_deliver,
    records=lambda env, arguments, data: [delivered_report(env, data)],
    confirmation=lambda env, arguments, data: env._(
        "%s is recorded as sent to the customer.", delivered_report(env, data).sudo().code
    ),
    category=CATEGORY,
)
def record_delivery(env, arguments):
    report, values = record_values(env, arguments)
    env[MODEL_TEST_REPORT_DELIVER].create(values).action_confirm()
    return {"id": report.id, "code": report.code or "", "delivery": delivery_of(report)}
