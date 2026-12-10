"""The assistant's reads of E-commerce orders, their quotations and the catalog, answered from the fields the order form
and its lists show. Sales reads the two feasibility answers with their reason group, never a machine, a tester, a
blocked parameter or a time of day."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.fields import Domain
from odoo.tools.misc import format_amount
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import (
    COLLECTION_POOL,
    MODEL_CANCELLATION_REQUEST,
    MODEL_ORDER,
    MODEL_PRODUCT,
    MODEL_QUOTATION,
    MODEL_SUPPORT_REQUEST,
    MODULE_COMMERCE,
    ORDER_STATUSES,
    PERIOD_DATES,
    PERIODS,
    QUOTATION_FOLLOW_UPS,
    QUOTATION_STATUSES,
    WAITING_LIMIT,
)
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.parts.chips import chip_name
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import required_date
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_SAMPLE_TYPE

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_ORDER, name)
        for name in (
            "_has_permission",
            "currency_id",
            "customer_id",
            "partner_id",
            "user_id",
            "state",
            "order_status",
            "quotation_follow_up",
            "source",
            "submitted_at",
            "claimed_at",
            "confirmed_at",
            "requested_date",
            "committed_date",
            "amount_untaxed",
            "amount_tax",
            "amount_total",
            "collection_method",
            "collection_address",
            "expected_collection_date",
            "collection_time",
            "collection_note",
            "expects_samples",
            "has_open_collection",
            "payment_deadline",
            "payment_method",
            "advance_mode",
            "advance_value",
            "balance_due",
            "quotation_ids",
            "quotation_approval",
            "approval_status",
            "approval_waiting_for",
            "can_perform",
            "can_perform_reason",
            "in_time",
            "in_time_reason",
            "priority_request",
            "priority_impact",
            "priority_earliest_date",
            "priority_review_status",
            "payment_status",
            "payment_request_id.kind",
            "payment_request_id.state",
            "payment_request_id.amount",
            "payment_request_id.verified_amount",
            "payment_request_id.pending_amount",
            "payment_request_id.remaining_amount",
            "payment_request_id.deadline",
            "order_line.product_id",
            "order_line.sample_type_id",
            "order_line.product_uom_qty",
            "order_line.price_unit",
            "order_line.discount",
            "order_line.price_subtotal",
            "order_line.expected_sample_count",
            "order_line.expected_sample_summary",
            "order_line.sampling_preservation",
            "order_line.linked_line_ids",
            "order_line.parameter_method_id",
            "order_line.offered_method_ids",
            "order_line.default_way_notice",
            "_latest_quotation",
            "_catalog_lines",
            "_discount_lines",
            "_approval_rejection_reason",
        )
    ),
    *(
        (MODEL_QUOTATION, name)
        for name in ("order_id", "revision", "status", "sent_at", "amount_total", "decline_reason")
    ),
    *(
        (MODEL_PRODUCT, name)
        for name in (
            "service_package_id",
            "parameter_id._default_way",
            "parameter_id._offered_ways",
            "list_price",
            "currency_id",
            "_catalog_domain",
            "_orderable_sample_types",
        )
    ),
    (MODEL_CUSTOMER, "partner_id"),
    *((MODEL_CANCELLATION_REQUEST, name) for name in ("order_id", "reason", "status")),
    *((MODEL_SUPPORT_REQUEST, name) for name in ("order_id", "subject", "status")),
]


def works_with_orders(env):
    """Whether orders exist in the person's database and they may read some."""
    return installed(MODULE_COMMERCE)(env) and env[MODEL_ORDER]._has_permission("read")


def label(record, field_name):
    """The label of a selection field's value, in the person's language; empty when it has none."""
    return selection_label(record, field_name, record[field_name]) if record[field_name] else ""


def day(record, value):
    """A stored date and time as the person's date; Sales is never given a time of day."""
    return fields.Datetime.context_timestamp(record, value).date().isoformat() if value else False


def money(record, amount):
    """An amount as the screen shows it, in the record's currency."""
    return format_amount(record.env, amount or 0.0, record.currency_id)


def order_of(env, arguments):
    return find_readable(env, MODEL_ORDER, arguments["order_id"])


def customer_partner(env, customer_id):
    """The contact of a customer, found among the customers the person may read."""
    customer = find_readable(env, MODEL_CUSTOMER, customer_id)
    return customer.partner_id


def customer_name(order):
    """The order's customer's name as stored, once."""
    return order.customer_id.name or order.partner_id.name or ""


def order_row(order):
    """An order as its list shows it."""
    return {
        "id": order.id,
        "name": order.name,
        "customer": customer_name(order),
        "status": label(order, "order_status"),
        "quotation": label(order, "quotation_follow_up"),
        "salesperson": order.user_id.name or "",
        "source": label(order, "source"),
        "created": day(order, order.create_date),
        "submitted": day(order, order.submitted_at),
        "confirmed": day(order, order.confirmed_at),
        "requested_date": order.requested_date,
        "expected_return_date": order.committed_date,
        "total": money(order, order.amount_total),
        "priority_request": label(order, "priority_request"),
    }


def way_row(line):
    """The way of testing of a parameter's line, the ways it can be chosen from on its sample type, and why its
    default way is unavailable when it is."""
    return {
        "way_of_testing": line.parameter_method_id.display_name or "",
        "ways_to_choose": [{"id": way.id, "name": way.display_name} for way in line.offered_method_ids],
        "default_way_notice": line.default_way_notice or "",
    }


def line_row(line):
    """An ordered parameter or package as the order form shows it, with its price and expected samples; a package with
    its parameters."""
    template = line.product_id.product_tmpl_id
    row = {
        "id": line.id,
        "item": line.product_id.display_name,
        "kind": "package" if template.service_package_id else "parameter",
        "sample_type": line.sample_type_id.display_name or "",
        "quantity": line.product_uom_qty,
        "unit_price": money(line.order_id, line.price_unit),
        "discount": line.discount,
        "subtotal": money(line.order_id, line.price_subtotal),
        "expected_samples": line.expected_sample_count,
        "sample_volume": line.expected_sample_summary or "",
        "preservation": line.sampling_preservation or "",
    }
    if template.service_package_id:
        row["parameters"] = [
            {"line_id": part.id, "parameter": part.product_id.display_name, **way_row(part)}
            for part in line.linked_line_ids
        ]
    else:
        row.update(way_row(line))
    return row


def payment_row(order):
    """What the order's current payment request asks, and how much of it is paid, waits for confirmation or is owed."""
    request = order.payment_request_id
    if not request:
        return None
    return {
        "kind": label(request, "kind"),
        "status": label(request, "state"),
        "amount": money(order, request.amount),
        "confirmed": money(order, request.verified_amount),
        "waiting_for_confirmation": money(order, request.pending_amount),
        "still_owed": money(order, request.remaining_amount),
        "deadline": day(order, request.deadline),
    }


def order_detail(order):
    """An order as its form shows it: lines, dates, status, quotation, feasibility, priority request and payment."""
    quotation = order._latest_quotation()
    return {
        **order_row(order),
        "contact": order.partner_id.name or "",
        "lines": [line_row(line) for line in order._catalog_lines()],
        "quotation_discounts": [
            {"item": line.name, "subtotal": money(order, line.price_subtotal)} for line in order._discount_lines()
        ],
        "untaxed_total": money(order, order.amount_untaxed),
        "tax": money(order, order.amount_tax),
        "collect_samples_at": label(order, "collection_method"),
        "pickup_address": order.collection_address or "",
        "pickup_day": order.expected_collection_date,
        "collection_time": label(order, "collection_time"),
        "collection_note": order.collection_note or "",
        "payment_deadline": day(order, order.payment_deadline),
        "payment_method": label(order, "payment_method"),
        "advance": label(order, "advance_mode"),
        "advance_value": order.advance_value,
        "balance_due": label(order, "balance_due"),
        "latest_quotation": {
            "code": quotation.code,
            "revision": quotation.revision,
            "status": label(quotation, "status"),
            "sent": day(order, quotation.sent_at),
            "total": money(order, quotation.amount_total),
            "decline_reason": quotation.decline_reason or "",
        }
        if quotation
        else None,
        "approval": label(order, "quotation_approval"),
        "approval_waiting_for": order.approval_waiting_for or "",
        "approval_decline_reason": order._approval_rejection_reason() if order.approval_status == "rejected" else "",
        "can_be_performed": label(order, "can_perform"),
        "can_be_performed_reason": order.can_perform_reason or "",
        "in_time": label(order, "in_time"),
        "in_time_reason": order.in_time_reason or "",
        "priority_request": label(order, "priority_request"),
        "priority_schedule_impact": label(order, "priority_impact"),
        "priority_earliest_date": order.priority_earliest_date,
        "priority_review": label(order, "priority_review_status"),
        "payment_status": label(order, "payment_status"),
        "payment_request": payment_row(order),
    }


def period_domain(env, field_name, arguments):
    """The orders whose date is in the period, or between the dates, given in the person's day."""
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")

    def utc(day_value):
        return datetime.combine(day_value, time.min, tzinfo=zone).astimezone(UTC).replace(tzinfo=None)

    domain = Domain.TRUE
    today = datetime.now(zone).date()
    period = arguments.get("period")
    if period:
        first = {
            "today": today,
            "this_week": today - timedelta(days=today.weekday()),
            "this_month": today.replace(day=1),
        }[period]
        domain &= Domain(field_name, ">=", utc(first))
    try:
        if arguments.get("date_from"):
            domain &= Domain(field_name, ">=", utc(required_date(arguments["date_from"])))
        if arguments.get("date_to"):
            domain &= Domain(field_name, "<", utc(required_date(arguments["date_to"]) + timedelta(days=1)))
    except ValueError as error:
        raise OperationRefused(env._("A date must be written as YYYY-MM-DD.")) from error
    return domain


UNCLAIMED = Domain("order_status", "=", "submitted") & Domain("user_id", "=", False)


@assistant_operation(
    "order.list",
    "List orders: the unclaimed queue, the person's own or all they may read, optionally by status, by where the "
    "quotation stands, unpaid, by customer (find it with record.find first), and created or confirmed in a period or "
    "between two dates. Unclaimed portal orders come first. Returns at most 50 orders with the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": ["queue", "mine", "all"]},
            "status": {"type": "string", "enum": list(ORDER_STATUSES)},
            "quotation": {
                "type": "string",
                "enum": list(QUOTATION_FOLLOW_UPS),
                "description": "Where the latest quotation stands; unpaid: sent and waiting for the customer to "
                "accept it by paying the advance",
            },
            "unpaid": {
                "type": "boolean",
                "description": "Only orders whose advance or balance is not verified in full; each row then gives "
                "that payment request: what it asks, what is confirmed, waits for the accountant or is still owed",
            },
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            "by": {"type": "string", "enum": list(PERIOD_DATES), "description": "The date a period applies to"},
            "period": {"type": "string", "enum": list(PERIODS)},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD, included"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many orders to skip, for the next page"},
        },
        "required": ["list"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading orders"),
    done_label=_lt("Read orders"),
    available=works_with_orders,
    records=lambda env, arguments, data: [listed(env, MODEL_ORDER, data["orders"])],
)
def list_orders(env, arguments):
    orders = env[MODEL_ORDER]
    domain = {
        "queue": UNCLAIMED,
        "mine": Domain("user_id", "=", env.uid),
        "all": Domain.TRUE,
    }[arguments["list"]]
    if arguments.get("status"):
        domain &= Domain("order_status", "=", arguments["status"])
    if arguments.get("quotation"):
        domain &= Domain("quotation_follow_up", "=", arguments["quotation"])
    if arguments.get("unpaid"):
        domain &= Domain("payment_request_id.state", "=", "open") & Domain("order_status", "!=", "cancelled")
    if arguments.get("customer_id"):
        domain &= Domain("customer_id", "=", customer_partner(env, arguments["customer_id"]).id)
    domain &= period_domain(env, PERIOD_DATES[arguments.get("by", "created")], arguments)
    offset = arguments.get("offset", 0)
    unclaimed = orders.search(domain & UNCLAIMED, order="submitted_at, id")
    others = orders.search(
        domain & ~UNCLAIMED,
        order="create_date desc, id desc",
        offset=max(offset - len(unclaimed), 0),
        limit=LIST_LIMIT,
    )
    found = (unclaimed[offset:] | others)[:LIST_LIMIT]
    if arguments.get("unpaid"):
        rows = [{**order_row(order), "payment_request": payment_row(order)} for order in found]
    else:
        rows = [order_row(order) for order in found]
    return {"count": orders.search_count(domain), "orders": rows}


@assistant_operation(
    "order.read",
    "Read one order by its id or by its number, such as S00036, in one call; record.find is not needed first for an "
    "exact order number. It answers the order itself: its lines, each a parameter or package the customer ordered, "
    "with prices and expected samples, a package's parameters listed within its line and not counted as lines, the way "
    "of testing of "
    "each parameter with the ways it can be chosen from and why its default way is unavailable, dates, status, every "
    "quotation sent for it and why the customer declined it, whether its quotation needs approval and why the approval "
    "was declined, the laboratory's two answers (can it be performed, in time) with their reason, the priority request "
    "and what is paid or still owed.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "number": {"type": "string", "description": "The order's number as the person wrote it, such as S00036"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading orders"),
    done_label=_lt("Read orders"),
    available=works_with_orders,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse(data["id"])],
)
def read_order(env, arguments):
    if arguments.get("order_id"):
        order = order_of(env, arguments)
    elif (arguments.get("number") or "").strip():
        number = arguments["number"].strip()
        order = env[MODEL_ORDER].search([("name", "=ilike", number)], limit=1)
        if not order:
            raise OperationRefused(env._("No order %s was found.", number))
    else:
        raise OperationRefused(env._("Name the order."))
    quotations = order.quotation_ids._filtered_access("read").sorted("revision", reverse=True)
    return {**order_detail(order), "quotations": [quotation_row(quotation) for quotation in quotations]}


def quotation_row(quotation):
    order = quotation.order_id
    return {
        "id": quotation.id,
        "code": quotation.code,
        "order": order.name,
        "order_id": order.id,
        "customer": customer_name(order),
        "revision": quotation.revision,
        "status": label(quotation, "status"),
        "sent": day(quotation, quotation.sent_at),
        "total": money(order, quotation.amount_total),
    }


@assistant_operation(
    "quotation.list",
    "List the quotations sent, of one order or of the person's orders, optionally by status, newest first. Returns at "
    "most 50 with the count of all.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "status": {"type": "string", "enum": list(QUOTATION_STATUSES)},
            "offset": {"type": "integer", "minimum": 0},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading quotations"),
    done_label=_lt("Read quotations"),
    available=works_with_orders,
    records=lambda env, arguments, data: [listed(env, MODEL_QUOTATION, data["quotations"])],
)
def list_quotations(env, arguments):
    quotations = env[MODEL_QUOTATION]
    if arguments.get("order_id"):
        domain = Domain("order_id", "=", order_of(env, arguments).id)
    else:
        domain = Domain("order_id.user_id", "=", env.uid)
    if arguments.get("status"):
        domain &= Domain("status", "=", arguments["status"])
    found = quotations.search(
        domain, order="sent_at desc, id desc", offset=arguments.get("offset", 0), limit=LIST_LIMIT
    )
    return {"count": quotations.search_count(domain), "quotations": [quotation_row(item) for item in found]}


def offered_ways(parameter, sample_type, partner):
    """The ways of testing the parameter offers the customer on the sample type, its default way first."""
    default = parameter._default_way(sample_type)
    return parameter._offered_ways(sample_type, partner).sorted(lambda way: way != default)


@assistant_operation(
    "catalog.find",
    "Find parameters and service packages on sale by name, with today's price and the sample types they can be "
    "ordered on, to put on an order. With a sample type, a parameter also gives the ways of testing that can be "
    "chosen on it, the default first.",
    {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The parameter's or package's name as the person wrote it"},
            "sample_type": {"type": "string", "description": "The sample type's name, to narrow the items"},
            "customer_id": {"type": "integer", "description": "The customer's id, whose own ways are left out"},
        },
        "required": ["text"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Looking up the catalog"),
    done_label=_lt("Looked up the catalog"),
    available=works_with_orders,
)
def find_catalog(env, arguments):
    partner = customer_partner(env, arguments["customer_id"]) if arguments.get("customer_id") else None
    sample_type = env[MODEL_SAMPLE_TYPE]
    if arguments.get("sample_type"):
        sample_type = sample_type.search([("name", "ilike", arguments["sample_type"])], limit=1)
        if not sample_type:
            raise OperationRefused(env._("No sample type %s was found.", arguments["sample_type"]))
    products = env[MODEL_PRODUCT]
    domain = products._catalog_domain(sample_type=sample_type or None, name=arguments["text"])
    items = []
    for product in products.search(domain, order="name", limit=LIST_LIMIT):
        offered = product._orderable_sample_types(partner)
        item = {
            "id": product.id,
            "name": product.display_name,
            "kind": "package" if product.sudo().service_package_id else "parameter",
            "price": format_amount(env, product.list_price, product.currency_id),
            "sample_types": [{"id": kind.id, "name": kind.display_name} for kind in offered],
        }
        parameter = product.sudo().parameter_id
        if sample_type and parameter and sample_type in offered:
            ways = offered_ways(parameter, sample_type, partner)
            item["ways_of_testing"] = [{"id": way.id, "name": way.display_name} for way in ways]
        items.append(item)
    chosen = {"id": sample_type.id, "name": sample_type.display_name} if sample_type else None
    return {"sample_type": chosen, "items": items}


def waiting(records, rows):
    """The count of the records and the first of them, as rows."""
    return {"count": len(records), "first": [rows(record) for record in records[:WAITING_LIMIT]]}


def request_row(request):
    return {
        "id": request.id,
        "name": chip_name(request.env, request),
        "reason": request.reason or "",
        "order": request.order_id.name,
        "order_id": request.order_id.id,
        "status": label(request, "status"),
        "created": day(request, request.create_date),
    }


@assistant_operation(
    "order.waiting",
    "What waits for the person in Sales: unclaimed orders to claim, their orders whose quotation is to send or "
    "waits for approval, whose priority request is to decide, whose sent quotation waits for the customer to accept "
    "it by paying the advance (or was declined, or expired), that are to "
    "confirm or whose sample collection is to start, and the cancellation and support requests waiting.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading what waits for you"),
    done_label=_lt("Read what waits for you"),
    available=works_with_orders,
    records=lambda env, arguments, data: (
        [
            listed(env, MODEL_ORDER, part["first"])
            for name, part in data.items()
            if name not in ("cancellation_requests", "support_requests")
        ]
        + [listed(env, MODEL_CANCELLATION_REQUEST, data["cancellation_requests"]["first"])]
    ),
)
def sales_waiting(env, arguments):
    orders = env[MODEL_ORDER]
    mine = Domain("user_id", "=", env.uid)
    claimed = mine & Domain("order_status", "=", "claimed")
    to_send = orders.search(claimed & Domain("state", "=", "draft"), order="claimed_at, id")
    confirmed = orders.search(
        mine & Domain("order_status", "=", "confirmed"), order="confirmed_at desc", limit=COLLECTION_POOL
    )
    cancellations = env[MODEL_CANCELLATION_REQUEST].search([("status", "=", "requested")], order="create_date, id")
    support = env[MODEL_SUPPORT_REQUEST].search([("status", "=", "open")], order="create_date, id")
    return {
        "to_claim": waiting(orders.search(UNCLAIMED, order="submitted_at, id"), order_row),
        "to_send": waiting(to_send.filtered(lambda order: not order.quotation_approval), order_row),
        "approval": waiting(to_send.filtered("quotation_approval"), order_row),
        "priority_to_decide": waiting(orders.search(mine & Domain("priority_request", "=", "requested")), order_row),
        "waiting_for_customer": waiting(
            orders.search(claimed & Domain("quotation_follow_up", "in", ["unpaid", "expired", "declined"])), order_row
        ),
        "to_confirm": waiting(
            orders.search(claimed & Domain("quotation_follow_up", "in", ["paid", "accepted"])), order_row
        ),
        "collection_to_start": waiting(
            confirmed.filtered(lambda order: order.expects_samples and not order.has_open_collection), order_row
        ),
        "cancellation_requests": waiting(cancellations, request_row),
        "support_requests": waiting(
            support,
            lambda request: {
                "id": request.id,
                "code": request.code,
                "subject": request.subject,
                "order": request.order_id.name or "",
                "created": day(request, request.create_date),
            },
        ),
    }
