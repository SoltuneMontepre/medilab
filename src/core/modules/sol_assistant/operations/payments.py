"""The assistant's reads and changes of customers' payments and invoices: the accountant confirms or rejects a cash or
transfer payment with the buttons of the payment form, and Sales records one with the order's Record payment dialog.
Every change of a payment is confirmed by the person first."""

import math
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import (
    BILLING_GROUPS,
    MODEL_INVOICE,
    MODEL_ORDER,
    MODEL_PAYMENT,
    MODEL_PAYMENT_REJECT,
    MODULE_COMMERCE,
    PERIODS,
    RECORDED_METHODS,
)
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.orders import (
    day,
    label,
    money,
    order_detail,
    order_of,
    period_domain,
    works_with_orders,
)
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.parts.chips import payment_name
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label

_lt = LazyTranslate(__name__)

PAYMENT_ARGUMENTS = {
    "type": "object",
    "properties": {"payment_id": {"type": "integer"}},
    "required": ["payment_id"],
    "additionalProperties": False,
}

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_PAYMENT, name)
        for name in (
            "currency_id",
            "partner_id.commercial_partner_id",
            "state",
            "amount",
            "method",
            "received_at",
            "memo",
            "collection_review",
            "reviewed_by_id",
            "reviewed_at",
            "rejection_reason",
            "exceeds_residual",
            "invoice_ids",
            "payment_request_id.order_id",
            "payment_request_id.kind",
            "payment_request_id.amount",
            "payment_request_id.remaining_amount",
            "payment_request_id.deadline",
            "_check_billing",
            "action_post",
        )
    ),
    *((MODEL_PAYMENT_REJECT, name) for name in ("payment_id", "reason", "action_reject")),
    *(
        (MODEL_INVOICE, name)
        for name in (
            "invoice_kind",
            "order_id",
            "partner_id.commercial_partner_id",
            "state",
            "payment_state",
            "amount_total",
            "amount_owed",
            "invoice_date",
            "invoice_date_due",
            "is_overdue",
        )
    ),
    *(
        (MODEL_ORDER, name)
        for name in ("currency_id", "customer_id", "can_record_collection", "action_record_collection")
    ),
]


def works_with_payments(env):
    """Whether payments exist in the person's database and they may read some."""
    if not installed(MODULE_COMMERCE)(env):
        return False
    try:
        env[MODEL_PAYMENT].check_access("read")
    except AccessError:
        return False
    return True


def reviews_payments(env):
    """Whether the person confirms and rejects payments, as the payment form's buttons allow."""
    return works_with_payments(env) and any(env.user.has_group(group) for group in BILLING_GROUPS)


def payment_of(env, arguments):
    return find_readable(env, MODEL_PAYMENT, arguments["payment_id"])


def payment_order(payment):
    """The order a payment is for, through its payment request or its invoices."""
    return payment.payment_request_id.order_id or payment.invoice_ids.order_id[:1]


def orders_of(payments):
    """The orders of payments that the person may read, for their chips."""
    return (payments.payment_request_id.order_id | payments.invoice_ids.order_id)._filtered_access("read")


def payment_row(payment):
    """A payment as the Payments list shows it; the day it was received, never its time."""
    order = payment_order(payment)
    return {
        "id": payment.id,
        "name": payment_name(payment.env, payment),
        "number": payment.name if payment.state != "draft" and payment.name not in (False, "/") else "",
        "customer": order.customer_id.name or payment.partner_id.commercial_partner_id.name or "",
        "amount": money(payment, payment.amount),
        "method": label(payment, "method"),
        "received": day(payment, payment.received_at),
        "order": order.name or "",
        "status": label(payment, "state"),
        "review": label(payment, "collection_review"),
    }


def payment_detail(payment):
    """A payment as its form shows it, with what it is for and who reviewed it."""
    request = payment.payment_request_id
    return {
        **payment_row(payment),
        "reference": payment.memo or "",
        "payment_request": {
            "kind": label(request, "kind"),
            "amount": money(request, request.amount),
            "still_owed": money(request, request.remaining_amount),
            "deadline": day(request, request.deadline),
        }
        if request
        else None,
        "invoices": [invoice.name for invoice in payment.invoice_ids if invoice.name],
        "reviewed_by": payment.reviewed_by_id.name or "",
        "reviewed": day(payment, payment.reviewed_at),
        "rejection_reason": payment.rejection_reason or "",
        "more_than_owed": payment.exceeds_residual,
    }


def invoice_row(invoice):
    """An invoice as its form shows it, with what is still owed."""
    return {
        "id": invoice.id,
        "name": invoice.name or "",
        "kind": label(invoice, "invoice_kind"),
        "customer": invoice.order_id.customer_id.name or invoice.partner_id.commercial_partner_id.name or "",
        "order": invoice.order_id.name or "",
        "status": label(invoice, "state"),
        "payment_status": label(invoice, "payment_state"),
        "total": money(invoice, invoice.amount_total),
        "still_owed": money(invoice, invoice.amount_owed),
        "due": invoice.invoice_date_due,
        "overdue": invoice.is_overdue,
    }


@assistant_operation(
    "payment.list",
    "List customers' cash, transfer and online payments: those waiting for the accountant's confirmation or all, "
    "optionally of one order and received in a period or between two dates, each named by its amount, customer and "
    "day, never by its id. The oldest waiting payment comes first. "
    "Returns at most 50 payments with the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": ["waiting", "all"]},
            "order_id": {"type": "integer"},
            "period": {"type": "string", "enum": list(PERIODS)},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD, included"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many payments to skip, for the next page"},
        },
        "required": ["list"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading payments"),
    done_label=_lt("Read payments"),
    available=works_with_payments,
    records=lambda env, arguments, data: [
        listed(env, MODEL_PAYMENT, data["payments"]),
        orders_of(listed(env, MODEL_PAYMENT, data["payments"])),
    ],
)
def list_payments(env, arguments):
    payments = env[MODEL_PAYMENT]
    domain = Domain("method", "!=", False) & period_domain(env, "received_at", arguments)
    if arguments["list"] == "waiting":
        domain &= Domain("state", "=", "draft")
    if arguments.get("order_id"):
        order = order_of(env, arguments)
        domain &= Domain("payment_request_id.order_id", "=", order.id) | Domain("invoice_ids.order_id", "=", order.id)
    order_by = "received_at, id" if arguments["list"] == "waiting" else "received_at desc, id desc"
    found = payments.search(domain, order=order_by, offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    return {"count": payments.search_count(domain), "payments": [payment_row(payment) for payment in found]}


@assistant_operation(
    "payment.read",
    "Read one payment by its id, from payment.list: amount, method, the day it was received, its order, payment "
    "request and invoices, and who confirmed or rejected it and why. A payment has no code: name it to the person by "
    "its name, never by its id.",
    PAYMENT_ARGUMENTS,
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading payments"),
    done_label=_lt("Read payments"),
    available=works_with_payments,
    records=lambda env, arguments, data: [
        env[MODEL_PAYMENT].browse(data["id"]),
        orders_of(env[MODEL_PAYMENT].browse(data["id"])),
    ],
)
def read_payment(env, arguments):
    return payment_detail(payment_of(env, arguments))


@assistant_operation(
    "invoice.read",
    "Read the invoices of one order, or one invoice by its id: kind, status, total, what is still owed, due date and "
    "whether it is overdue. Invoices across orders are listed with invoice.list.",
    {
        "type": "object",
        "properties": {"invoice_id": {"type": "integer"}, "order_id": {"type": "integer"}},
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading invoices"),
    done_label=_lt("Read invoices"),
    available=works_with_payments,
    records=lambda env, arguments, data: [listed(env, MODEL_INVOICE, data["invoices"])],
)
def read_invoices(env, arguments):
    if arguments.get("invoice_id"):
        invoices = find_readable(env, MODEL_INVOICE, arguments["invoice_id"])
    elif arguments.get("order_id"):
        invoices = env[MODEL_INVOICE].search(
            Domain("order_id", "=", order_of(env, arguments).id) & Domain("invoice_kind", "!=", False),
            order="invoice_date, id",
        )
    else:
        raise OperationRefused(env._("Name the invoice or the order."))
    return {"invoices": [invoice_row(invoice) for invoice in invoices]}


def reviewable(env, arguments):
    """The payment the accountant confirms or rejects, refused as the payment form's buttons refuse it."""
    payment = payment_of(env, arguments)
    payment._check_billing()
    if payment.state != "draft":
        raise OperationRefused(env._("Only a payment waiting for the accountant is confirmed or rejected."))
    return payment


def checked_against(env, payment):
    """What the accountant checks a payment against the bank statement or the cash before deciding: its amount,
    method, the time it was received, its reference, its order and its customer."""
    order = payment_order(payment)
    customer = order.customer_id.name or payment.partner_id.commercial_partner_id.name
    return [
        change(env._("Amount"), "", money(payment, payment.amount)),
        change(env._("Method"), "", label(payment, "method")),
        payment.received_at and change(env._("Received"), "", spoken_time(env, payment.received_at)),
        payment.memo and change(env._("Reference"), "", payment.memo),
        order and change(env._("Order"), "", order.name),
        customer and change(env._("Customer"), "", customer),
    ]


def review_summary(env, arguments, after, reason=None):
    """A payment's status before and after the accountant's decision, with what they check it against."""
    payment = reviewable(env, arguments)
    return fields_summary(
        payment,
        [
            change(env._("Status"), label(payment, "state"), after),
            reason and change(env._("Reason"), "", reason),
            *checked_against(env, payment),
        ],
    )


def reviewed(env, data):
    """The payment a review changed, read back as the person, for its confirmation."""
    payment = env[MODEL_PAYMENT].browse(data["id"])
    return {"payment": payment_name(env, payment), "status": label(payment, "state")}


@assistant_operation(
    "payment.confirm",
    "Confirm a cash or transfer payment waiting for the accountant, as the payment form's Confirm button does: it is "
    "applied to its payment request or invoice and the customer receives the receipt. The system's refusal, such as a "
    "deadline that passed, is returned as it is.",
    PAYMENT_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: review_summary(env, arguments, env._("Confirmed")),
    category="quotations-invoices",
    label=_lt("Confirming a payment"),
    done_label=_lt("Confirmed a payment"),
    available=reviews_payments,
    records=lambda env, arguments, data: [env[MODEL_PAYMENT].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._("The payment of %(payment)s is %(status)s.", **reviewed(env, data)),
)
def confirm_payment(env, arguments):
    payment = payment_of(env, arguments)
    payment.action_post()
    return payment_detail(payment)


def reason_given(env, arguments):
    if not arguments["reason"].strip():
        raise OperationRefused(env._("A rejected payment needs a reason."))
    return arguments["reason"]


@assistant_operation(
    "payment.reject",
    "Reject a payment waiting for the accountant, with the reason the salesperson and the customer receive, as the "
    "payment form's Reject dialog does. Ask for the reason; never write one.",
    {
        "type": "object",
        "properties": {"payment_id": {"type": "integer"}, "reason": {"type": "string"}},
        "required": ["payment_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: review_summary(
        env,
        arguments,
        selection_label(payment_of(env, arguments), "state", "canceled"),
        reason=reason_given(env, arguments),
    ),
    category="quotations-invoices",
    label=_lt("Rejecting a payment"),
    done_label=_lt("Rejected a payment"),
    available=reviews_payments,
    records=lambda env, arguments, data: [env[MODEL_PAYMENT].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "The payment of %(payment)s is %(status)s; the reason was sent.", **reviewed(env, data)
    ),
)
def reject_payment(env, arguments):
    payment = payment_of(env, arguments)
    reason_given(env, arguments)
    env[MODEL_PAYMENT_REJECT].create({"payment_id": payment.id, "reason": arguments["reason"]}).action_reject()
    return payment_detail(payment)


def received_at_of(env, text):
    """When the money was received, given in the person's time zone, in UTC as MediLab keeps it."""
    try:
        local = datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError as error:
        raise OperationRefused(env._("A time must be written as YYYY-MM-DD HH:MM.")) from error
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return local.replace(tzinfo=zone).astimezone(UTC).replace(tzinfo=None)


def amount_of(env, arguments, record):
    """The amount received, in the currency of the record it is for; refused with more decimals than the currency
    has, such as 324.775 ₫ read with the dot between thousands as a decimal point."""
    try:
        amount = float(arguments["amount"])
    except (TypeError, ValueError) as error:
        raise OperationRefused(env._("Enter an amount greater than zero.")) from error
    if amount <= 0:
        raise OperationRefused(env._("Enter an amount greater than zero."))
    currency = record.currency_id
    if currency and not math.isclose(amount, currency.round(amount), abs_tol=currency.rounding / 1000):
        raise OperationRefused(
            env._(
                "%(amount)s has more decimals than %(currency)s, which has %(digits)s. Give the amount as a plain "
                "number, without a dot or comma between thousands.",
                amount=arguments["amount"],
                currency=currency.name,
                digits=currency.decimal_places,
            )
        )
    return amount


def collectable(env, arguments):
    """The order Sales records a payment for, refused as its Record payment button refuses it."""
    order = order_of(env, arguments)
    order.check_access("write")
    if not order.can_record_collection:
        raise OperationRefused(env._("Order %s has no payment request or unpaid final invoice.", order.name))
    return order


def record_summary(env, arguments):
    order = collectable(env, arguments)
    return fields_summary(
        order,
        [
            change(env._("Amount"), "", money(order, amount_of(env, arguments, order))),
            change(env._("Method"), "", selection_label(env[MODEL_PAYMENT], "method", arguments["method"])),
            arguments.get("received_at") and change(env._("Received"), "", arguments["received_at"]),
            arguments.get("reference") and change(env._("Reference"), "", arguments["reference"]),
        ],
    )


@assistant_operation(
    "payment.record",
    "Record cash or a bank transfer Sales received for an order, as the order's Record payment dialog does; it waits "
    "for the accountant's confirmation. Ask for the amount and the method; never assume the whole amount owed.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "amount": {
                "type": "number",
                "description": "The amount received, in the order's currency, as a plain number without a separator between "
                "thousands: 324.775 ₫ is 324775",
            },
            "method": {"type": "string", "enum": list(RECORDED_METHODS)},
            "received_at": {"type": "string", "description": "YYYY-MM-DD HH:MM; now when not given"},
            "reference": {"type": "string", "description": "The bank or cash reference"},
        },
        "required": ["order_id", "amount", "method"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=record_summary,
    category="quotations-invoices",
    label=_lt("Recording a payment"),
    done_label=_lt("Recorded a payment"),
    available=works_with_orders,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "A payment of %(amount)s for order %(order)s is recorded and waits for the accountant's confirmation.",
        amount=money(order_of(env, arguments), amount_of(env, arguments, order_of(env, arguments))),
        order=data["name"],
    ),
)
def record_payment(env, arguments):
    order = order_of(env, arguments)
    received_at = received_at_of(env, arguments["received_at"]) if arguments.get("received_at") else None
    # The dialog's Record button passes its fields to the order's method; an empty time is now.
    order.action_record_collection(
        amount_of(env, arguments, order), arguments["method"], received_at, arguments.get("reference")
    )
    return order_detail(order)
