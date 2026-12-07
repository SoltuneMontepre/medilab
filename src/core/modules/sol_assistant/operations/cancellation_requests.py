"""The assistant's reads and decisions of a customer's cancellation request, made by the Accept and Decline buttons of
the request's form. Deciding one affects the customer and the laboratory, so the person always confirms it first. No
refund is offered or computed: a paid advance is settled with the customer outside MediLab."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_CANCELLATION_REQUEST, MODEL_ORDER, MODULE_COMMERCE
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.orders import day, label, order_row
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.parts.chips import chip_name
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label, warning

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_CANCELLATION_REQUEST, "order_id"),
    (MODEL_CANCELLATION_REQUEST, "reason"),
    (MODEL_CANCELLATION_REQUEST, "status"),
    (MODEL_CANCELLATION_REQUEST, "requested_by_id"),
    (MODEL_CANCELLATION_REQUEST, "decided_by_id"),
    (MODEL_CANCELLATION_REQUEST, "decided_at"),
    (MODEL_CANCELLATION_REQUEST, "reply"),
    (MODEL_CANCELLATION_REQUEST, "_has_permission"),
    (MODEL_CANCELLATION_REQUEST, "action_accept"),
    (MODEL_CANCELLATION_REQUEST, "action_decline"),
    (MODEL_ORDER, "order_status"),
    (MODEL_ORDER, "locked"),
    (MODEL_ORDER, "_cancellation_block_message"),
    (MODEL_ORDER, "_check_no_pending_collection"),
]

# The status of a request Sales has not decided yet.
REQUESTED = "requested"

REQUEST_ARGUMENTS = {
    "type": "object",
    "properties": {
        "request_id": {"type": "integer", "description": "The cancellation request's id, from order.waiting"}
    },
    "required": ["request_id"],
    "additionalProperties": False,
}


def works_with_requests(env):
    """Whether cancellation requests exist in the person's database and they may read them."""
    return installed(MODULE_COMMERCE)(env) and env[MODEL_CANCELLATION_REQUEST]._has_permission("read")


def decides_requests(env):
    """Whether the person accepts and declines cancellation requests, as the form's buttons allow."""
    return works_with_requests(env) and env[MODEL_CANCELLATION_REQUEST]._has_permission("edit")


def request_of(env, arguments):
    return find_readable(env, MODEL_CANCELLATION_REQUEST, arguments["request_id"])


def request_detail(request):
    """A cancellation request as its form shows it, with its order and, while it waits, why Sales cannot accept it."""
    order = request.order_id
    blocked = request.status == REQUESTED and order._cancellation_block_message()
    return {
        "id": request.id,
        "name": chip_name(request.env, request),
        "order": order_row(order),
        "reason": request.reason or "",
        "status": label(request, "status"),
        "requested_by": request.requested_by_id.name or "",
        "requested": day(request, request.create_date),
        "decided_by": request.decided_by_id.name or "",
        "decided": day(request, request.decided_at),
        "reply": request.reply or "",
        "why_sales_cannot_accept": blocked or "",
        "what_sales_can_do": request.env._(
            "MediLab does not cancel an order once its samples are collected: decline with a reply, and turn to the "
            "Head of Sales."
        )
        if blocked
        else "",
    }


@assistant_operation(
    "cancellation_request.read",
    "Read a customer's cancellation request by its id, from order.waiting: its order, the customer's reason, its "
    "status, who sent it and when, the decision and the reply, and while it waits why Sales cannot accept it. MediLab "
    "takes no change request on an order: once the samples are collected the request is declined with a reply and "
    "Sales turns to the Head of Sales.",
    REQUEST_ARGUMENTS,
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading a cancellation request"),
    done_label=_lt("Read a cancellation request"),
    available=works_with_requests,
    records=lambda env, arguments, data: [request_of(env, arguments), request_of(env, arguments).order_id],
)
def read_request(env, arguments):
    return request_detail(request_of(env, arguments))


def to_decide(env, arguments):
    """The request the person accepts or declines, refused as its form's buttons refuse it."""
    request = request_of(env, arguments)
    request.check_access("write")
    if request.status != REQUESTED:
        raise OperationRefused(env._("The cancellation request of order %s is already decided.", request.order_id.name))
    return request


def acceptable(env, arguments):
    """The request whose acceptance cancels its order, refused as accepting it is refused."""
    request = to_decide(env, arguments)
    order = request.order_id
    message = order._cancellation_block_message()
    if message:
        raise OperationRefused(message)
    order._check_no_pending_collection()
    if order.locked:
        raise OperationRefused(env._("Order %s is locked; it is unlocked before it is cancelled.", order.name))
    return request


def status_change(env, request, after):
    return change(env._("Status"), label(request, "status"), selection_label(request, "status", after))


def accept_summary(env, arguments):
    request = acceptable(env, arguments)
    order = request.order_id
    return fields_summary(
        request,
        [
            status_change(env, request, "accepted"),
            change(
                env._("Order %s", order.name),
                label(order, "order_status"),
                selection_label(order, "order_status", "cancelled"),
            ),
        ],
        warnings=[
            warning(env._("Accepting cancels the order and its laboratory work. A paid advance is not returned."))
        ],
    )


def decided(env, arguments):
    return env[MODEL_CANCELLATION_REQUEST].browse(arguments["request_id"])


@assistant_operation(
    "cancellation_request.accept",
    "Accept a customer's cancellation request, as its Accept button does: the whole order and its laboratory work are "
    "cancelled and the customer is e-mailed. MediLab refuses it once the samples are collected, a test is completed "
    "or a result released, or while a payment awaits the accountant. No refund is offered or computed.",
    REQUEST_ARGUMENTS,
    TIER_CONFIRM,
    summary=accept_summary,
    category="priority-orders",
    label=_lt("Accepting a cancellation request"),
    done_label=_lt("Accepted a cancellation request"),
    available=decides_requests,
    records=lambda env, arguments, data: [decided(env, arguments), decided(env, arguments).order_id],
    confirmation=lambda env, arguments, data: env._(
        "The cancellation request of order %(order)s is accepted; the order is %(status)s and the customer is "
        "e-mailed.",
        order=decided(env, arguments).order_id.name,
        status=label(decided(env, arguments).order_id, "order_status"),
    ),
)
def accept_request(env, arguments):
    request = acceptable(env, arguments)
    request.action_accept()
    return request_detail(request)


def reply_of(env, arguments):
    reply = (arguments["reply"] or "").strip()
    if not reply:
        raise OperationRefused(env._("Ask the person what to reply to the customer; never write the reply."))
    return reply


def decline_summary(env, arguments):
    request = to_decide(env, arguments)
    return fields_summary(
        request,
        [
            status_change(env, request, "declined"),
            change(env._("Reply to the customer"), request.reply or "", reply_of(env, arguments)),
        ],
    )


@assistant_operation(
    "cancellation_request.decline",
    "Decline a customer's cancellation request with the reply the customer reads on the order and by e-mail, as its "
    "Decline button does; the order is unchanged. The reply is the person's words: ask for it, never write it.",
    {
        "type": "object",
        "properties": {
            "request_id": {"type": "integer", "description": "The cancellation request's id, from order.waiting"},
            "reply": {"type": "string", "description": "The reply to the customer, as the person gave it"},
        },
        "required": ["request_id", "reply"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=decline_summary,
    category="priority-orders",
    label=_lt("Declining a cancellation request"),
    done_label=_lt("Declined a cancellation request"),
    available=decides_requests,
    records=lambda env, arguments, data: [decided(env, arguments), decided(env, arguments).order_id],
    confirmation=lambda env, arguments, data: env._(
        "The cancellation request of order %s is declined, and the customer is e-mailed the reply.",
        decided(env, arguments).order_id.name,
    ),
)
def decline_request(env, arguments):
    request = to_decide(env, arguments)
    request.write({"reply": reply_of(env, arguments)})
    request.action_decline()
    return request_detail(request)
