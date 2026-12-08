"""The assistant's reads and changes of reconciliation days, on which the accountant matches each day's PayOS transfers
with their payments: the buttons of the day's form that create the missing payments, accept the differences with a
reason and lock the day. Every change is confirmed by the person first."""

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODULE_COMMERCE
from odoo.addons.sol_assistant.constants.finance import (
    DAY_READINESS,
    DAY_STATUSES,
    MODEL_DIFFERENCE_ACCEPT,
    MODEL_RECONCILIATION_DAY,
    TRANSFER_ORDER,
)
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.order_checks import rehearse
from odoo.addons.sol_assistant.operations.orders import label, money
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import (
    LINE_ADDED,
    LINE_CHANGED,
    change,
    fields_summary,
    line,
    selection_label,
    warning,
)

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_RECONCILIATION_DAY, "day"),
    (MODEL_RECONCILIATION_DAY, "status"),
    (MODEL_RECONCILIATION_DAY, "readiness"),
    (MODEL_RECONCILIATION_DAY, "transfer_count"),
    (MODEL_RECONCILIATION_DAY, "matched_count"),
    (MODEL_RECONCILIATION_DAY, "missing_payment_count"),
    (MODEL_RECONCILIATION_DAY, "review_count"),
    (MODEL_RECONCILIATION_DAY, "unaccepted_count"),
    (MODEL_RECONCILIATION_DAY, "transfer_total"),
    (MODEL_RECONCILIATION_DAY, "payment_total"),
    (MODEL_RECONCILIATION_DAY, "difference_total"),
    (MODEL_RECONCILIATION_DAY, "locked_at"),
    (MODEL_RECONCILIATION_DAY, "locked_by_id"),
    (MODEL_RECONCILIATION_DAY, "transaction_ids.payment_id"),
    (MODEL_RECONCILIATION_DAY, "transaction_ids.reconciliation_state"),
    (MODEL_RECONCILIATION_DAY, "transaction_ids.payos_transferred_at"),
    (MODEL_RECONCILIATION_DAY, "transaction_ids.difference_note"),
    (MODEL_RECONCILIATION_DAY, "_has_permission"),
    (MODEL_RECONCILIATION_DAY, "_check_permission"),
    (MODEL_RECONCILIATION_DAY, "action_post_missing_payments"),
    (MODEL_RECONCILIATION_DAY, "action_lock"),
    (MODEL_DIFFERENCE_ACCEPT, "day_id"),
    (MODEL_DIFFERENCE_ACCEPT, "note"),
    (MODEL_DIFFERENCE_ACCEPT, "action_accept"),
]

DAY_ARGUMENTS = {
    "type": "object",
    "properties": {"day_id": {"type": "integer"}},
    "required": ["day_id"],
    "additionalProperties": False,
}


def works_with_days(env):
    """Whether reconciliation days exist in the person's database and they may read them."""
    return installed(MODULE_COMMERCE)(env) and env[MODEL_RECONCILIATION_DAY]._has_permission("read")


def reconciles(env):
    """Whether the person works on reconciliation days, as the day form's buttons allow."""
    return works_with_days(env) and env[MODEL_RECONCILIATION_DAY]._has_permission("edit")


def day_row(day):
    """A day as the Reconciliation days list shows it."""
    return {
        "id": day.id,
        "day": day.day,
        "status": label(day, "status"),
        "readiness": label(day, "readiness"),
        "transfers": day.transfer_count,
        "matched": day.matched_count,
        "missing_payments": day.missing_payment_count,
        "awaiting_confirmation": day.review_count,
        "differences_to_accept": day.unaccepted_count,
        "transfer_total": money(day, day.transfer_total),
        "payment_total": money(day, day.payment_total),
        "difference": money(day, day.difference_total),
    }


def transfer_row(transfer):
    """A PayOS transfer of the day with the payment recorded for it and how they compare."""
    payment = transfer.payment_id
    return {
        "reference": transfer.reference or "",
        "amount": money(transfer, transfer.amount),
        "transferred": spoken_time(transfer.env, transfer.payos_transferred_at)
        if transfer.payos_transferred_at
        else "",
        "reconciliation": label(transfer, "reconciliation_state"),
        "payment": payment.name or "",
        "payment_amount": money(transfer, payment.amount) if payment else "",
        "payment_status": label(payment, "state") if payment else "",
        "accepted_because": transfer.difference_note or "",
    }


def blockers(env, day):
    """What stops the day from being locked, as the day form's banner says it."""
    if day.status == "locked":
        return []
    return [
        text
        for count, text in (
            (day.missing_payment_count, env._("Some completed transfers have no payment.")),
            (day.review_count, env._("Some payments await confirmation or rejection.")),
            (
                day.unaccepted_count,
                env._("Some transfers differ from their payment and the difference is not accepted."),
            ),
        )
        if count
    ]


def day_detail(env, day):
    """A day as its form shows it: its counts and totals, what stops it from being locked and its transfers, those
    that keep it open first."""
    transfers = day.transaction_ids.sorted(
        lambda transfer: (TRANSFER_ORDER.index(transfer.reconciliation_state or "incomplete"), transfer.id)
    )
    return {
        **day_row(day),
        "locked_by": day.locked_by_id.name or "",
        "locked": spoken_time(env, day.locked_at) if day.locked_at else "",
        "stops_locking": blockers(env, day),
        "transfer_count": len(transfers),
        "transfer_list": [transfer_row(transfer) for transfer in transfers[:LIST_LIMIT]],
    }


@assistant_operation(
    "reconciliation_day.list",
    "List the reconciliation days of PayOS transfers, the newest first: all, open or locked, or by whether they can "
    "be locked, optionally between two dates; each with its counts of transfers, missing payments, payments awaiting "
    "confirmation and differences, and its totals. Returns at most 50 days with the count of all.",
    {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": list(DAY_STATUSES)},
            "readiness": {"type": "string", "enum": list(DAY_READINESS)},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD, included"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many days to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading reconciliation days"),
    done_label=_lt("Read reconciliation days"),
    available=works_with_days,
    records=lambda env, arguments, data: [listed(env, MODEL_RECONCILIATION_DAY, data["days"])],
)
def list_days(env, arguments):
    days = env[MODEL_RECONCILIATION_DAY]
    domain = Domain.TRUE
    if arguments.get("status"):
        domain &= Domain("status", "=", arguments["status"])
    try:
        if arguments.get("date_from"):
            domain &= Domain("day", ">=", fields.Date.to_date(arguments["date_from"]))
        if arguments.get("date_to"):
            domain &= Domain("day", "<=", fields.Date.to_date(arguments["date_to"]))
    except ValueError as error:
        raise OperationRefused(env._("A date must be written as YYYY-MM-DD.")) from error
    found = days.search(domain, order="day desc")
    # Whether a day can be locked is worked out from its transfers, so it is chosen among the days found.
    if arguments.get("readiness"):
        found = found.filtered(lambda day: day.readiness == arguments["readiness"])
    offset = arguments.get("offset", 0)
    return {"count": len(found), "days": [day_row(day) for day in found[offset : offset + LIST_LIMIT]]}


def day_of(env, arguments):
    return find_readable(env, MODEL_RECONCILIATION_DAY, arguments["day_id"])


@assistant_operation(
    "reconciliation_day.read",
    "Read one reconciliation day by its id, or by its date: its status, counts and totals, what stops it from being "
    "locked, and its PayOS transfers with their payments, those that keep it open first. A date no day was opened "
    "for answers so.",
    {
        "type": "object",
        "properties": {"day_id": {"type": "integer"}, "day": {"type": "string", "description": "YYYY-MM-DD"}},
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading reconciliation days"),
    done_label=_lt("Read reconciliation days"),
    available=works_with_days,
    records=lambda env, arguments, data: [env[MODEL_RECONCILIATION_DAY].browse(data["id"])],
)
def read_day(env, arguments):
    if arguments.get("day_id"):
        return day_detail(env, day_of(env, arguments))
    if not arguments.get("day"):
        raise OperationRefused(env._("Name the day or its date."))
    try:
        date = fields.Date.to_date(arguments["day"])
    except ValueError as error:
        raise OperationRefused(env._("A date must be written as YYYY-MM-DD.")) from error
    day = env[MODEL_RECONCILIATION_DAY].search([("day", "=", date)], limit=1)
    if not day:
        raise OperationRefused(env._("No reconciliation day was opened for %s.", arguments["day"]))
    return day_detail(env, day)


def open_day(env, arguments):
    """The open day the accountant works on, refused as the day form refuses its buttons."""
    day = day_of(env, arguments)
    day._check_permission("edit")
    if day.status == "locked":
        raise OperationRefused(env._("A locked day stays locked."))
    return day


def worked_on(env, arguments):
    """The day a change was made on, read back as the person, for its confirmation."""
    day = env[MODEL_RECONCILIATION_DAY].browse(arguments["day_id"])
    return {"day": day.display_name, "status": label(day, "status")}


def missing_summary(env, arguments):
    day = open_day(env, arguments)
    missing = day.transaction_ids.filtered(lambda transfer: transfer.state == "done" and not transfer.payment_id)
    if not missing:
        raise OperationRefused(env._("Every completed transfer of this day has a payment."))
    return fields_summary(
        day,
        [change(env._("Missing payments"), str(len(missing)), "0")],
        lines=[
            line(LINE_ADDED, transfer.reference or "", [change(env._("Amount"), "", money(transfer, transfer.amount))])
            for transfer in missing
        ],
        warnings=[
            warning(
                env._(
                    "A transfer to the order's current payment request is posted and applied at once; a late "
                    "transfer or one for an earlier request waits for your confirmation."
                )
            )
        ],
    )


@assistant_operation(
    "reconciliation_day.post_missing",
    "Create a payment for each completed PayOS transfer of an open day that has none, as the day form's Create "
    "missing payments button does.",
    DAY_ARGUMENTS,
    TIER_CONFIRM,
    summary=missing_summary,
    category="quotations-invoices",
    label=_lt("Creating missing payments"),
    done_label=_lt("Created missing payments"),
    available=reconciles,
    records=lambda env, arguments, data: [env[MODEL_RECONCILIATION_DAY].browse(arguments["day_id"])],
    confirmation=lambda env, arguments, data: env._(
        "The missing payments of %(day)s are created; %(waiting)s await confirmation.",
        day=worked_on(env, arguments)["day"],
        waiting=data["awaiting_confirmation"],
    ),
)
def post_missing(env, arguments):
    day = open_day(env, arguments)
    day.action_post_missing_payments()
    return day_detail(env, day)


def reason_given(env, arguments):
    if not arguments["reason"].strip():
        raise OperationRefused(env._("Accepting the differences needs a reason."))
    return arguments["reason"]


def differences_summary(env, arguments):
    day = open_day(env, arguments)
    reason = reason_given(env, arguments)
    differences = day.transaction_ids.filtered(lambda transfer: transfer.reconciliation_state == "difference")
    if not differences:
        raise OperationRefused(env._("This day has no differences to accept."))
    return fields_summary(
        day,
        [change(env._("Reason"), "", reason)],
        lines=[
            line(
                LINE_CHANGED,
                transfer.reference or "",
                [
                    change(env._("Transfer"), "", money(transfer, transfer.amount)),
                    change(
                        env._("Payment"),
                        "",
                        money(transfer, transfer.payment_id.amount) if transfer.payment_id else "",
                    ),
                ],
            )
            for transfer in differences
        ],
    )


@assistant_operation(
    "reconciliation_day.accept_differences",
    "Accept every difference of an open day between a PayOS transfer and its payment, with the reason, as the day "
    "form's Accept differences dialog does. Ask for the reason; never write one.",
    {
        "type": "object",
        "properties": {"day_id": {"type": "integer"}, "reason": {"type": "string"}},
        "required": ["day_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=differences_summary,
    category="quotations-invoices",
    label=_lt("Accepting differences"),
    done_label=_lt("Accepted differences"),
    available=reconciles,
    records=lambda env, arguments, data: [env[MODEL_RECONCILIATION_DAY].browse(arguments["day_id"])],
    confirmation=lambda env, arguments, data: env._(
        "The differences of %(day)s are accepted with your reason.", day=worked_on(env, arguments)["day"]
    ),
)
def accept_differences(env, arguments):
    day = open_day(env, arguments)
    env[MODEL_DIFFERENCE_ACCEPT].create({"day_id": day.id, "note": reason_given(env, arguments)}).action_accept()
    return day_detail(env, day)


def lock_summary(env, arguments):
    day = open_day(env, arguments)
    # The Lock button's own checks refuse a day with missing payments, payments to confirm or open differences.
    rehearse(env, day.action_lock)
    return fields_summary(
        day,
        [change(env._("Status"), label(day, "status"), selection_label(day, "status", "locked"))],
        warnings=[
            warning(
                env._(
                    "After locking, the online payments of this day can no longer be changed, and the day cannot be "
                    "reopened."
                ),
                acknowledge=True,
            )
        ],
    )


@assistant_operation(
    "reconciliation_day.lock",
    "Lock a reconciliation day whose transfers all have a confirmed, matching or accepted payment, as the day form's "
    "Lock day button does. A locked day is never reopened.",
    DAY_ARGUMENTS,
    TIER_CONFIRM,
    summary=lock_summary,
    category="quotations-invoices",
    label=_lt("Locking a reconciliation day"),
    done_label=_lt("Locked a reconciliation day"),
    available=reconciles,
    records=lambda env, arguments, data: [env[MODEL_RECONCILIATION_DAY].browse(arguments["day_id"])],
    confirmation=lambda env, arguments, data: env._("%(day)s is %(status)s.", **worked_on(env, arguments)),
)
def lock_day(env, arguments):
    day = open_day(env, arguments)
    day.action_lock()
    return day_detail(env, day)
