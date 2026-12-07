"""The assistant's reads and changes of customer support: the support requests Sales answers, read with the phone's
serializers, and the Take and Close buttons and the reply of the request's form; a customer's profile and the accounts
flagged as possible duplicates; the feedback customers gave on completed orders. A reply reaches the customer, so it
is shown word for word and sent only once the person confirms it."""

from odoo import fields
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools import plaintext2html
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_ORDER, MODEL_SUPPORT_REQUEST, MODULE_COMMERCE, PERIODS
from odoo.addons.sol_assistant.constants.finance import (
    COMMENT,
    COMMENT_SUBTYPE,
    FEEDBACK_MAX,
    FEEDBACK_MIN,
    MODEL_SALES_TERMS,
    SUPPORT_CLOSED,
    SUPPORT_LISTS,
    SUPPORT_STATUSES,
)
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ, TIER_WRITE
from odoo.addons.sol_assistant.operations.order_checks import rehearse
from odoo.addons.sol_assistant.operations.orders import (
    day,
    label,
    order_of,
    period_domain,
    works_with_orders,
)
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_SUPPORT_REQUEST, "status"),
    (MODEL_SUPPORT_REQUEST, "order_id"),
    (MODEL_SUPPORT_REQUEST, "customer_id"),
    (MODEL_SUPPORT_REQUEST, "handled_by_id"),
    (MODEL_SUPPORT_REQUEST, "closed_at"),
    (MODEL_SUPPORT_REQUEST, "_has_permission"),
    (MODEL_SUPPORT_REQUEST, "_may_handle"),
    (MODEL_SUPPORT_REQUEST, "_mobile_values"),
    (MODEL_SUPPORT_REQUEST, "_mobile_detail"),
    (MODEL_SUPPORT_REQUEST, "_mobile_list"),
    (MODEL_SUPPORT_REQUEST, "_mobile_waiting"),
    (MODEL_SUPPORT_REQUEST, "action_take"),
    (MODEL_SUPPORT_REQUEST, "action_close"),
    (MODEL_SUPPORT_REQUEST, "message_post"),
    (MODEL_CUSTOMER, "citizen_id"),
    (MODEL_CUSTOMER, "duplicate_of_id"),
    (MODEL_CUSTOMER, "possible_duplicate_ids"),
    (MODEL_CUSTOMER, "partner_id.email_bounced"),
    (MODEL_CUSTOMER, "partner_id._display_address"),
    (MODEL_CUSTOMER, "_has_field_access"),
    (MODEL_SALES_TERMS, "customer_id"),
    (MODEL_SALES_TERMS, "allow_credit"),
    (MODEL_ORDER, "customer_id"),
    (MODEL_ORDER, "order_status"),
    (MODEL_ORDER, "feedback_rating"),
    (MODEL_ORDER, "feedback_comment"),
    (MODEL_ORDER, "rating_ids.consumed"),
    (MODEL_ORDER, "_feedback"),
]

REQUEST_ARGUMENTS = {
    "type": "object",
    "properties": {"request_id": {"type": "integer"}},
    "required": ["request_id"],
    "additionalProperties": False,
}


def works_with_support(env):
    """Whether support requests exist in the person's database and they may read some."""
    return installed(MODULE_COMMERCE)(env) and env[MODEL_SUPPORT_REQUEST]._has_permission("read")


def handles_support(env):
    """Whether the person takes and answers support requests, as Sales does on the request's form."""
    return works_with_support(env) and env[MODEL_SUPPORT_REQUEST]._may_handle()


def works_with_customers(env):
    """Whether the person reads customers' profiles and feedback: those who read orders, never a tester."""
    return works_with_orders(env)


def request_of(env, arguments):
    return find_readable(env, MODEL_SUPPORT_REQUEST, arguments["request_id"])


def request_row(request):
    """A support request as the phone's list gives it, with its status in words and the day it was opened."""
    row = request._mobile_values()[0]
    return {**row, "status": label(request, "status"), "opened_at": day(request, request.create_date)}


def message_time(env, value):
    """When a message was written, in the person's time zone."""
    return fields.Datetime.context_timestamp(env.user, value).strftime("%Y-%m-%d %H:%M") if value else ""


def request_detail(request):
    """A support request with the messages the customer and Sales wrote to each other, as the phone reads it, and
    what the person may do with it; internal notes are left out."""
    detail = request._mobile_detail()
    times = {message.id: message.date for message in request.message_ids}
    return {
        **detail,
        "status": label(request, "status"),
        "opened_at": day(request, request.create_date),
        "closed_at": day(request, request.closed_at),
        "messages": [
            {**message, "date": message_time(request.env, times.get(message["id"]))} for message in detail["messages"]
        ],
        "actions": {**detail["actions"], "close": request.status != SUPPORT_CLOSED and request.has_access("write")},
    }


@assistant_operation(
    "support_request.list",
    "List customers' support requests: those waiting for the person's answer (theirs and those nobody took), the "
    "person's own open and answered ones, those nobody took, or all they may read, optionally by status, order or "
    "customer (find it with record.find first) and opened in a period or between two dates. Returns at most 50 "
    "requests with the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": list(SUPPORT_LISTS)},
            "status": {"type": "string", "enum": list(SUPPORT_STATUSES)},
            "order_id": {"type": "integer"},
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            "period": {"type": "string", "enum": list(PERIODS)},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD, included"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many requests to skip, for the next page"},
        },
        "required": ["list"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading support requests"),
    done_label=_lt("Read support requests"),
    available=works_with_support,
    records=lambda env, arguments, data: [listed(env, MODEL_SUPPORT_REQUEST, data["requests"])],
)
def list_requests(env, arguments):
    requests = env[MODEL_SUPPORT_REQUEST]
    domain = period_domain(env, "create_date", arguments)
    if arguments.get("status"):
        domain &= Domain("status", "=", arguments["status"])
    if arguments.get("order_id"):
        domain &= Domain("order_id", "=", order_of(env, arguments).id)
    if arguments.get("customer_id"):
        domain &= Domain("customer_id", "=", find_readable(env, MODEL_CUSTOMER, arguments["customer_id"]).id)
    offset = arguments.get("offset", 0)
    if arguments["list"] == "all":
        found = requests.search(domain, offset=offset, limit=LIST_LIMIT)
        return {"count": requests.search_count(domain), "requests": [request_row(request) for request in found]}
    # The other lists are the phone's, narrowed by the arguments.
    found = {
        "waiting": requests._mobile_waiting,
        "mine": lambda: requests._mobile_list("mine"),
        "untaken": lambda: requests._mobile_list("waiting"),
    }[arguments["list"]]().filtered_domain(domain)
    return {"count": len(found), "requests": [request_row(request) for request in found[offset : offset + LIST_LIMIT]]}


@assistant_operation(
    "support_request.read",
    "Read one support request by its id: subject, customer, order, status, who handles it and the conversation "
    "between the customer and Sales, and whether the person may take, answer or close it.",
    REQUEST_ARGUMENTS,
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading support requests"),
    done_label=_lt("Read support requests"),
    available=works_with_support,
    records=lambda env, arguments, data: [env[MODEL_SUPPORT_REQUEST].browse(data["id"])],
)
def read_request(env, arguments):
    return request_detail(request_of(env, arguments))


def handled(env, arguments):
    """The request a change was made on, read back as the person, for its confirmation."""
    request = env[MODEL_SUPPORT_REQUEST].browse(arguments["request_id"])
    return {"request": request.display_name, "status": label(request, "status")}


def take_tier(env, arguments):
    """Taking a request nobody handles is the person's own work; one another person handles is not."""
    request = env[MODEL_SUPPORT_REQUEST].search([("id", "=", arguments.get("request_id"))], limit=1)
    handler = request.sudo().handled_by_id
    return TIER_CONFIRM if handler and handler != env.user else TIER_WRITE


def take_summary(env, arguments):
    request = request_of(env, arguments)
    if not request._may_handle():
        raise AccessError(env._("You may not take support requests."))
    # The Take button's own checks refuse a request already taken or closed.
    rehearse(env, request.action_take)
    return fields_summary(request, [change(env._("Handled by"), "", env.user.name)])


@assistant_operation(
    "support_request.take",
    "Take a support request nobody handles yet, as the request form's Take button does: the person handles it and it "
    "goes into their to-do list. A request someone else took first is refused with MediLab's message.",
    REQUEST_ARGUMENTS,
    take_tier,
    summary=take_summary,
    category="quotations-invoices",
    label=_lt("Taking a support request"),
    done_label=_lt("Took a support request"),
    available=handles_support,
    records=lambda env, arguments, data: [env[MODEL_SUPPORT_REQUEST].browse(arguments["request_id"])],
    confirmation=lambda env, arguments, data: env._(
        "You handle support request %(request)s now.", request=handled(env, arguments)["request"]
    ),
)
def take_request(env, arguments):
    request = request_of(env, arguments)
    request.action_take()
    return request_detail(request)


def answerable(env, arguments):
    """The request the person answers, refused as its form refuses a reply."""
    request = request_of(env, arguments)
    if not request.has_access("write"):
        raise AccessError(env._("You may not answer this support request."))
    if request.status == SUPPORT_CLOSED:
        raise OperationRefused(env._("%s is closed.", request.display_name))
    return request


def reply_given(env, arguments):
    if not arguments["text"].strip():
        raise OperationRefused(env._("Write the reply to the customer first."))
    return arguments["text"].strip()


def reply_summary(env, arguments):
    request = answerable(env, arguments)
    text = reply_given(env, arguments)
    handler = request.sudo().handled_by_id
    return fields_summary(
        request,
        [
            change(env._("Reply to %s", request.customer_id.sudo().display_name), "", text),
            not handler and change(env._("Handled by"), "", env.user.name),
            request.status == "open"
            and change(env._("Status"), label(request, "status"), selection_label(request, "status", "answered")),
        ],
    )


@assistant_operation(
    "support_request.reply",
    "Send the customer a reply on a support request, as a message on the request's form does: the customer is "
    "notified, the request is answered and a request nobody took becomes the person's. The text is sent word for word "
    "as given; draft it from the person's words when asked and show it, never add facts they did not give.",
    {
        "type": "object",
        "properties": {"request_id": {"type": "integer"}, "text": {"type": "string"}},
        "required": ["request_id", "text"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=reply_summary,
    category="quotations-invoices",
    label=_lt("Replying to a customer"),
    done_label=_lt("Replied to a customer"),
    available=handles_support,
    records=lambda env, arguments, data: [env[MODEL_SUPPORT_REQUEST].browse(arguments["request_id"])],
    confirmation=lambda env, arguments, data: env._(
        "Your reply was sent on %(request)s, which is %(status)s.", **handled(env, arguments)
    ),
)
def reply_to_request(env, arguments):
    request = answerable(env, arguments)
    request.message_post(
        body=plaintext2html(reply_given(env, arguments)), message_type=COMMENT, subtype_xmlid=COMMENT_SUBTYPE
    )
    return request_detail(request)


def close_summary(env, arguments):
    request = request_of(env, arguments)
    # The Close button's own checks refuse a request already closed or one the person may not change.
    rehearse(env, request.action_close)
    return fields_summary(
        request, [change(env._("Status"), label(request, "status"), selection_label(request, "status", "closed"))]
    )


@assistant_operation(
    "support_request.close",
    "Close a support request once the customer's question is settled, as the request form's Close button does. The "
    "customer may no longer write on it and opens a new request for more help.",
    REQUEST_ARGUMENTS,
    TIER_CONFIRM,
    summary=close_summary,
    category="quotations-invoices",
    label=_lt("Closing a support request"),
    done_label=_lt("Closed a support request"),
    available=handles_support,
    records=lambda env, arguments, data: [env[MODEL_SUPPORT_REQUEST].browse(arguments["request_id"])],
    confirmation=lambda env, arguments, data: env._(
        "Support request %(request)s is %(status)s.", **handled(env, arguments)
    ),
)
def close_request(env, arguments):
    request = request_of(env, arguments)
    request.action_close()
    return request_detail(request)


def contact_row(partner):
    return {
        "name": partner.name or "",
        "position": partner.function or "",
        "email": partner.email or "",
        "phone": partner.phone or "",
    }


def credit_of(env, customer):
    """Whether the customer may order on credit, for whoever may read the customer's sales terms; None otherwise."""
    terms = env[MODEL_SALES_TERMS]
    if not terms.has_access("read"):
        return None
    return bool(terms.search([("customer_id", "=", customer.id)], limit=1).allow_credit)


def customer_detail(env, customer):
    """A customer's profile as its form shows it to the person: identity, addresses, contact people, whether its
    e-mail bounced or it is flagged as a possible duplicate, how many orders the person may read and its credit."""
    partner = customer.partner_id
    citizen_field = customer._fields["citizen_id"]
    return {
        "id": customer.id,
        "code": customer.code or "",
        "name": partner.display_name or "",
        "business": partner.is_company,
        "tax_code": partner.vat or "",
        "citizen_id": (customer.citizen_id or "") if customer._has_field_access(citizen_field, "read") else None,
        "email": partner.email or "",
        "email_bounced": partner.email_bounced,
        "phone": partner.phone or "",
        "address": partner._display_address(without_name=True).strip(),
        "default_contact": customer.default_contact_id.name or "",
        "contacts": [contact_row(person) for person in partner.child_ids if person.type == "contact"],
        "possible_duplicate_of": customer.duplicate_of_id.display_name or "",
        "possible_duplicates": [duplicate.display_name for duplicate in customer.possible_duplicate_ids],
        "orders": env[MODEL_ORDER].search_count([("customer_id", "=", customer.id)]),
        "on_credit": credit_of(env, customer),
    }


@assistant_operation(
    "customer.read",
    "Read a customer's profile by its id (find it with record.find first): tax code, citizen ID for who may read it, "
    "e-mail and whether it bounced, phone, address, contact people, whether it is flagged as a possible duplicate, "
    "how many orders it has and whether it may order on credit.",
    {
        "type": "object",
        "properties": {"customer_id": {"type": "integer"}},
        "required": ["customer_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading a customer"),
    done_label=_lt("Read a customer"),
    available=works_with_customers,
    records=lambda env, arguments, data: [env[MODEL_CUSTOMER].browse(data["id"])],
)
def read_customer(env, arguments):
    return customer_detail(env, find_readable(env, MODEL_CUSTOMER, arguments["customer_id"]))


@assistant_operation(
    "customer.duplicates",
    "List the self-registered customer accounts flagged as possible duplicates of an existing customer, which Sales "
    "reviews, the oldest first. Returns at most 50 with the count of all.",
    {
        "type": "object",
        "properties": {
            "offset": {"type": "integer", "minimum": 0, "description": "How many to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading possible duplicates"),
    done_label=_lt("Read possible duplicates"),
    available=works_with_customers,
    records=lambda env, arguments, data: [listed(env, MODEL_CUSTOMER, data["customers"])],
)
def list_duplicates(env, arguments):
    customers = env[MODEL_CUSTOMER]
    domain = Domain("duplicate_of_id", "!=", False)
    found = customers.search(domain, order="create_date, id", offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    return {
        "count": customers.search_count(domain),
        "customers": [
            {
                "id": customer.id,
                "code": customer.code or "",
                "name": customer.partner_id.display_name or "",
                "tax_code": customer.partner_id.vat or "",
                "email": customer.partner_id.email or "",
                "registered": day(customer, customer.create_date),
                "possible_duplicate_of": {
                    "id": customer.duplicate_of_id.id,
                    "code": customer.duplicate_of_id.code or "",
                    "name": customer.duplicate_of_id.partner_id.display_name or "",
                },
            }
            for customer in found
        ],
    }


def feedback_row(order):
    """The rating and comment a customer gave on a completed order, as the order's Feedback tab shows them."""
    return {
        "id": order.id,
        "order": order.name,
        "customer": order.customer_id.display_name or order.partner_id.display_name or "",
        "rating": order.feedback_rating or None,
        "comment": order.feedback_comment or "",
        "given": day(order, order._feedback().write_date),
    }


@assistant_operation(
    "order.feedback",
    "Read the rating, from 1 to 5, and the comment the customer gave on a completed order; none while it has none. "
    "Only the customer gives feedback, on the portal.",
    {
        "type": "object",
        "properties": {"order_id": {"type": "integer"}},
        "required": ["order_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading feedback"),
    done_label=_lt("Read feedback"),
    available=works_with_customers,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse(data["id"])],
)
def read_feedback(env, arguments):
    order = order_of(env, arguments)
    return {**feedback_row(order), "status": label(order, "order_status")}


@assistant_operation(
    "feedback.list",
    "List the feedback customers gave on completed orders, the newest first: optionally of one customer (find it with "
    "record.find first), at most a rating, and given in a period or between two dates. Returns at most 50 with the "
    "count of all.",
    {
        "type": "object",
        "properties": {
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            "max_rating": {
                "type": "integer",
                "minimum": FEEDBACK_MIN,
                "description": f"{FEEDBACK_MIN} to {FEEDBACK_MAX}",
            },
            "period": {"type": "string", "enum": list(PERIODS)},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD, included"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading feedback"),
    done_label=_lt("Read feedback"),
    available=works_with_customers,
    records=lambda env, arguments, data: [listed(env, MODEL_ORDER, data["feedback"])],
)
def list_feedback(env, arguments):
    orders = env[MODEL_ORDER]
    given = Domain("rating_ids.consumed", "=", True)
    if arguments.get("max_rating"):
        given &= Domain("rating_ids.rating", "<=", arguments["max_rating"])
    domain = given & period_domain(env, "rating_ids.write_date", arguments)
    if arguments.get("customer_id"):
        domain &= Domain("customer_id", "=", find_readable(env, MODEL_CUSTOMER, arguments["customer_id"]).id)
    found = orders.search(domain).sorted(lambda order: (order._feedback().write_date, order.id), reverse=True)
    offset = arguments.get("offset", 0)
    return {"count": len(found), "feedback": [feedback_row(order) for order in found[offset : offset + LIST_LIMIT]]}
