"""The assistant's changes to a sent quotation and its approval: extending its payment deadline as the order form's
field does, and the quotations whose approval waits for the Head of Sales, who signs them in the order's own signing
dialog."""

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import FINISHED_ORDER_STATUSES, MODEL_ORDER, MODEL_QUOTATION
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_READ, TIER_SIGN
from odoo.addons.sol_assistant.operations import order_checks
from odoo.addons.sol_assistant.operations.order_changes import ORDER_ARGUMENTS, deadline_of, done, spoken_day, the_order
from odoo.addons.sol_assistant.operations.orders import (
    label,
    money,
    order_detail,
    order_of,
    order_row,
    works_with_orders,
)
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.signing import signing_step
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_ORDER, name)
        for name in (
            "state",
            "order_status",
            "payment_deadline",
            "approval_status",
            "approval_can_sign",
            "customer_id",
            "user_id",
            "_latest_quotation",
            "_approval_figures",
        )
    ),
    (MODEL_QUOTATION, "status"),
]


def local_day(order, moment):
    return spoken_day(order.env, fields.Datetime.context_timestamp(order, moment).date()) if moment else ""


def extended(env, arguments):
    """The new payment deadline, refused where the order form does not show the field or the day has passed."""
    order = order_of(env, arguments)
    if order.state == "draft" or order.order_status in ("confirmed", *FINISHED_ORDER_STATUSES):
        raise OperationRefused(
            env._("Only the payment deadline of a sent quotation whose order is not confirmed is extended.")
        )
    deadline = deadline_of(env, order, arguments)
    if deadline is None or deadline <= fields.Datetime.now():
        raise OperationRefused(env._("Give a payment deadline that is still to come."))
    return order, deadline


def extend_summary(env, arguments):
    order, deadline = extended(env, arguments)
    order_checks.rehearse(env, lambda: order.write({"payment_deadline": deadline}))
    quotation = order._latest_quotation()
    return fields_summary(
        order,
        [
            change(env._("Payment deadline"), local_day(order, order.payment_deadline), local_day(order, deadline)),
            quotation.status == "expired"
            and change(env._("Quotation"), label(quotation, "status"), selection_label(quotation, "status", "sent")),
        ],
    )


@assistant_operation(
    "quotation.extend",
    "Extend the payment deadline of an order's sent quotation, as the order form's Payment deadline does, until the "
    "order is confirmed; an expired quotation and its advance request become open again.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "payment_deadline": {"type": "string", "description": "YYYY-MM-DD, the new last day to pay"},
        },
        "required": ["order_id", "payment_deadline"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=extend_summary,
    category="quotations-invoices",
    label=_lt("Extending a quotation"),
    done_label=_lt("Extended a quotation"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The payment deadline of order %(order)s is now %(day)s.",
        order=done(env, data).name,
        day=local_day(done(env, data), done(env, data).payment_deadline),
    ),
)
def extend_quotation(env, arguments):
    order, deadline = extended(env, arguments)
    order.write({"payment_deadline": deadline})
    return order_detail(order)


def approval_row(order):
    """An order whose quotation waits for approval, with the discount share and total the approval is asked for."""
    discount, total = order._approval_figures()
    return {**order_row(order), "discount": f"{discount:.2f}%", "total": money(order, total)}


@assistant_operation(
    "quotation.waiting_approval",
    "List the quotations whose approval waits for the person's signature, as the Head of Sales sees them on their "
    "orders, with each one's discount share and total.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading the quotations to approve"),
    done_label=_lt("Read the quotations to approve"),
    available=works_with_orders,
    records=lambda env, arguments, data: [listed(env, MODEL_ORDER, data["orders"])],
)
def waiting_approval(env, arguments):
    orders = env[MODEL_ORDER].search(
        Domain("approval_status", "=", "requested") & Domain("state", "=", "draft"), order="write_date, id"
    )
    mine = orders.filtered("approval_can_sign")
    return {"count": len(mine), "orders": [approval_row(order) for order in mine]}


def quotation_to_approve(env, arguments):
    """The order whose quotation waits for the person's approval, checked as its Approve button checks it before the
    signing code is asked."""
    order = order_of(env, arguments)
    if order.state != "draft" or order.approval_status != "requested" or not order.approval_can_sign:
        raise OperationRefused(env._("The quotation of order %s does not wait for your approval.", order.name))
    return order


def approve_summary(env, arguments):
    order = quotation_to_approve(env, arguments)
    step = signing_step(env, order)
    if step["blocked"]:
        raise OperationRefused(step["blocked"])
    discount, total = order._approval_figures()
    return fields_summary(
        order,
        [
            change(env._("Customer"), "", order.customer_id.name or ""),
            change(env._("Discount"), "", f"{discount:.2f}%"),
            change(env._("Total"), "", money(order, total)),
            change(env._("Salesperson"), "", order.user_id.name or ""),
        ],
    )


def approved(env, arguments, data):
    order = env[MODEL_ORDER].browse(arguments["order_id"])
    if order.approval_status == "approved":
        return env._("The quotation of order %s was approved.", order.name)
    return env._("Sign the approval of the quotation of order %s in its signing dialog.", order.name)


@assistant_operation(
    "quotation.approve",
    "Approve an order's quotation that waits for the person's approval, found with quotation.waiting_approval. It is "
    "signed: MediLab checks it and opens the order's signing dialog, where the person signs. Declining it is done on "
    "the order, not here.",
    ORDER_ARGUMENTS,
    TIER_SIGN,
    summary=approve_summary,
    category="quotations-invoices",
    label=_lt("Approving a quotation"),
    done_label=_lt("Approved a quotation"),
    available=works_with_orders,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse(arguments["order_id"])],
    confirmation=approved,
)
def approve_quotation(env, arguments):
    order = quotation_to_approve(env, arguments)
    return {"sign": {"model": order._name, "id": order.id}, "order": order_detail(order)}
