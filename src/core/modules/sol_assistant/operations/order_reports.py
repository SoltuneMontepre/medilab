"""The delivery of orders' issued reports, as Sales reads it on the order's Report Delivery tab and in Reports to
Deliver: Sales starts every delivery without reading reports, and sees an order's report only once it is issued. Days
are given as dates; the pickup appointment is Sales' own and keeps its time."""

from odoo import fields
from odoo.fields import Domain
from odoo.tools.sql import escape_psql
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_ORDER
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.orders import day, label, order_of, works_with_orders
from odoo.addons.sol_assistant.operations.test_reports import CATEGORY
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation

# The orders of Reports to Deliver: their current report is issued and not sent yet.
TO_DELIVER = [("report_delivery_stage", "in", ["waiting", "held", "pickup", "posting"])]
STAGES = ("waiting", "held", "pickup", "posting", "sent")

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_ORDER, "report_delivery_stage"),
    (MODEL_ORDER, "report_delivery_late"),
    (MODEL_ORDER, "report_code"),
    (MODEL_ORDER, "report_issued_at"),
    (MODEL_ORDER, "report_waiting_days"),
    (MODEL_ORDER, "report_recipient"),
    (MODEL_ORDER, "report_pickup_at"),
    (MODEL_ORDER, "report_delivery_started_at"),
    (MODEL_ORDER, "report_delivery_started_by"),
    (MODEL_ORDER, "report_delivered_at"),
    (MODEL_ORDER, "report_delivered_by"),
    (MODEL_ORDER, "can_start_report_delivery"),
    (MODEL_ORDER, "result_status"),
    (MODEL_ORDER, "test_request_status"),
]


def appointment(order, value):
    """The pickup appointment in the person's time zone, as YYYY-MM-DD HH:MM."""
    return fields.Datetime.context_timestamp(order, value).strftime("%Y-%m-%d %H:%M") if value else False


def order_of_number(env, number):
    """The order with that number among those the person may read."""
    order = env[MODEL_ORDER].search([("name", "=ilike", escape_psql(number.strip()))], limit=1)
    if not order:
        raise OperationRefused(env._("No order %s was found.", number))
    return order


def delivery_row(order):
    """The delivery of the order's current report, as the order's Report Delivery tab shows it."""
    return {
        "id": order.id,
        "order": order.name,
        "customer": order.partner_id.commercial_partner_id.display_name or "",
        "report": order.report_code or "",
        "stage": label(order, "report_delivery_stage"),
        "issued_on": day(order, order.report_issued_at),
        "waiting_days": order.report_waiting_days,
        "late": order.report_delivery_late,
        "method": label(order, "report_delivery_method"),
        "recipient": order.report_recipient or "",
        "pickup_at": appointment(order, order.report_pickup_at),
        "started_on": day(order, order.report_delivery_started_at),
        "started_by": order.report_delivery_started_by or "",
        "delivered_on": day(order, order.report_delivered_at),
        "delivered_by": order.report_delivered_by or "",
        "can_start": order.can_start_report_delivery,
    }


@assistant_operation(
    "order.reports_to_deliver",
    "The orders whose issued report is not sent to the customer yet, as Reports to Deliver lists them, oldest issue "
    "first: the report's number, its delivery stage (waiting for Sales, held for payment, waiting for pickup, "
    "posting), days waiting and whether it is late, the method, recipient and pickup appointment, who started it and "
    "whether the person may start it now. Optionally only the late ones or one stage. With an order's number or id, "
    "the report delivery of that one order, sent or not, with the order's Result and laboratory status. Sales sees an "
    "order's report only once it is issued, to deliver it; a draft report, its review and its signing are the "
    "laboratory's and Sales does not read them. Before issue the order has no report here: say where its Result stands "
    "(Ready means its results are approved and paid, not that its report is issued). For one order, call this with its "
    "number; do not look it up first. Returns at most 50 orders with the count of all.",
    {
        "type": "object",
        "properties": {
            "order": {
                "type": "string",
                "description": "One order's number, such as S00004, to read its report's delivery",
            },
            "order_id": {"type": "integer", "description": "One order's id, to read its report's delivery"},
            "late": {"type": "boolean", "description": "Only the reports waiting longer than the setting allows"},
            "stage": {"type": "string", "enum": list(STAGES), "description": "Only the reports at this stage"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Finding the reports to deliver"),
    done_label=_lt("Found the reports to deliver"),
    available=works_with_orders,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse([row["id"] for row in data["orders"]])],
    category=CATEGORY,
)
def orders_reports_to_deliver(env, arguments):
    if arguments.get("order") or "order_id" in arguments:
        order = order_of_number(env, arguments["order"]) if arguments.get("order") else order_of(env, arguments)
        row = {
            **delivery_row(order),
            "result": label(order, "result_status"),
            "laboratory_status": label(order, "test_request_status"),
        }
        return {"count": 1, "orders": [row]}
    domain = Domain(TO_DELIVER)
    if "stage" in arguments:
        domain = Domain("report_delivery_stage", "=", arguments["stage"])
    if arguments.get("late"):
        domain &= Domain("report_delivery_late", "=", True)
    found = env[MODEL_ORDER].search(domain)
    found = found.sorted(lambda order: (order.report_issued_at or fields.Datetime.now(), order.id))
    return {"count": len(found), "orders": [delivery_row(order) for order in found[:LIST_LIMIT]]}
