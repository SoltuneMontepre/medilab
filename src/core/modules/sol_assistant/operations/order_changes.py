"""The assistant's changes to E-commerce orders, made by the methods the order form's buttons and dialogs call. Creating
or editing the person's own draft is a write; anything that reaches the customer, commits the laboratory or affects
another person asks them first. A quotation that needs approval is signed on the order, by the person."""

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.fields import Command, Domain
from odoo.tools.misc import format_amount, format_date
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import (
    ADVANCE_MODES,
    BALANCE_DUE,
    MODEL_COLLECTION_START,
    MODEL_ORDER,
    MODEL_PRODUCT,
    MODEL_QUOTATION_SEND,
    PAYMENT_METHODS,
)
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_SIGN, TIER_WRITE
from odoo.addons.sol_assistant.operations.orders import (
    customer_partner,
    label,
    money,
    order_detail,
    order_of,
    works_with_orders,
)
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_COMMITTED_DATE_CHANGE,
    MODEL_CUSTOMER,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
)

_lt = LazyTranslate(__name__)

# The group of the Head of Sales, who alone may send a quotation without an advance.
ALL_ORDERS_GROUP = "sol_commerce.group_all_orders"
# The context the order form's Send quotation button sets to check the order before its dialog opens.
QUOTATION_DIALOG = "medilab_quotation_dialog"

ORDER_ARGUMENTS = {
    "type": "object",
    "properties": {"order_id": {"type": "integer", "description": "The order's id"}},
    "required": ["order_id"],
    "additionalProperties": False,
}
NEW_LINE = {
    "type": "object",
    "properties": {
        "item_id": {"type": "integer", "description": "The parameter's or package's id, from catalog.find"},
        "sample_type_id": {"type": "integer", "description": "The sample type's id, from catalog.find"},
        "quantity": {"type": "integer", "minimum": 1, "description": "How many samples it is tested on"},
        "way_id": {"type": "integer", "description": "The way of testing's id, from catalog.find, for a parameter"},
    },
    "required": ["item_id", "sample_type_id", "quantity"],
}
DATES = {
    "requested_date": {"type": "string", "description": "YYYY-MM-DD, the date the customer wants the results"},
    "pickup_day": {"type": "string", "description": "YYYY-MM-DD, the day agreed for the samples to be picked up"},
}
NOT_GUESSED = (
    " Ask the person for the customer, each item's sample type and quantity, and any date they did not give; never "
    "fill one in."
)


def mine_or_confirm(env, arguments):
    """A change to an order of the person's own is a write; to another person's order it asks them first."""
    return TIER_WRITE if order_of(env, arguments).user_id == env.user else TIER_CONFIRM


def done(env, data):
    """The order a change answers, read back as the person."""
    return env[MODEL_ORDER].browse(data["id"])


def the_order(env, arguments, data):
    return [done(env, data)]


def date_of(env, text, name):
    try:
        return fields.Date.to_date(text)
    except ValueError as error:
        raise OperationRefused(env._("The %s must be written as YYYY-MM-DD.", name)) from error


def moment_of(env, text):
    """A date and time the person gave in their time zone, in UTC as MediLab keeps it."""
    try:
        local = datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError as error:
        raise OperationRefused(env._("A time must be written as YYYY-MM-DD HH:MM.")) from error
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return local.replace(tzinfo=zone).astimezone(UTC).replace(tzinfo=None)


def spoken_day(env, value):
    return format_date(env, value) if value else ""


def dates_of(env, arguments):
    """The order's dates the arguments set."""
    values = {}
    if "requested_date" in arguments:
        values["requested_date"] = date_of(env, arguments["requested_date"], "requested_date")
    if "pickup_day" in arguments:
        values["expected_collection_date"] = date_of(env, arguments["pickup_day"], "pickup_day")
    return values


def dates_summary(env, order, arguments):
    values = dates_of(env, arguments)
    return [
        "requested_date" in values
        and change(
            env._("Requested date"), spoken_day(env, order.requested_date), spoken_day(env, values["requested_date"])
        ),
        "expected_collection_date" in values
        and change(
            env._("Expected sample pickup"),
            spoken_day(env, order.expected_collection_date),
            spoken_day(env, values["expected_collection_date"]),
        ),
    ]


def item_of(env, line):
    """The parameter or package on sale a new line names; another is not found."""
    if not isinstance(line, dict) or not {"item_id", "sample_type_id", "quantity"} <= line.keys():
        raise OperationRefused(env._("Each line needs its item, sample type and quantity: ask the person for them."))
    products = env[MODEL_PRODUCT]
    item = products.search(products._catalog_domain() & Domain("id", "=", line["item_id"]), limit=1)
    if not item:
        raise OperationRefused(env._("No parameter or package %s is on sale.", line["item_id"]))
    return item


def line_values(env, line):
    """A new order line as the order form creates it."""
    item = item_of(env, line)
    if not isinstance(line["quantity"], int) or line["quantity"] < 1:
        raise OperationRefused(env._("A line's quantity must be a whole number of at least 1."))
    values = {
        "product_id": item.product_variant_ids[:1].id,
        "product_uom_qty": line["quantity"],
        "sample_type_id": find_readable(env, MODEL_SAMPLE_TYPE, line["sample_type_id"]).id,
    }
    if line.get("way_id"):
        values["parameter_method_id"] = find_readable(env, MODEL_PARAMETER_METHOD, line["way_id"]).id
    return values


def added(env, line):
    """A new line as a change: what it orders, at today's catalog price, as the form shows it."""
    item = item_of(env, line)
    sample_type = find_readable(env, MODEL_SAMPLE_TYPE, line["sample_type_id"])
    price = format_amount(env, item.list_price, item.currency_id)
    return change(f"{item.display_name}, {sample_type.display_name}", "", f"{line['quantity']} × {price}")


def line_text(line):
    """What an order line holds, with its price as the form shows it."""
    way = line.parameter_method_id.display_name
    text = (
        f"{line.product_uom_qty:g} × {money(line.order_id, line.price_unit)}, {line.sample_type_id.display_name or ''}"
    )
    return f"{text}, {way}" if way else text


def line_name(line):
    return f"{line.product_id.display_name}, {line.sample_type_id.display_name or ''}"


@assistant_operation(
    "order.create",
    "Create a draft order for a customer, as Sales creates one on the orders screen, with its parameters and packages "
    "found with catalog.find, each on a sample type and in a quantity, and the dates the person gave. Find the "
    "customer with record.find first." + NOT_GUESSED,
    {
        "type": "object",
        "properties": {
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            "lines": {"type": "array", "items": NEW_LINE},
            **DATES,
        },
        "required": ["customer_id", "lines"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    summary=lambda env, arguments: fields_summary(
        env[MODEL_ORDER],
        [
            change(env._("Customer"), "", find_readable(env, MODEL_CUSTOMER, arguments["customer_id"]).display_name),
            *(added(env, line) for line in arguments["lines"]),
            *dates_summary(env, env[MODEL_ORDER], arguments),
        ],
    ),
    category="priority-orders",
    label=_lt("Creating an order"),
    done_label=_lt("Created an order"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s was created for %(customer)s, %(total)s.",
        order=done(env, data).name,
        customer=done(env, data).customer_id.display_name,
        total=money(done(env, data), done(env, data).amount_total),
    ),
)
def create_order(env, arguments):
    if not arguments["lines"]:
        raise OperationRefused(env._("An order needs at least one parameter or package: ask the person which."))
    partner = customer_partner(env, arguments["customer_id"])
    customer = find_readable(env, MODEL_CUSTOMER, arguments["customer_id"])
    order = (
        env[MODEL_ORDER]
        .with_context(medilab_sales_order=True)
        .create(
            {
                "customer_id": partner.id,
                "partner_id": (customer.default_contact_id or partner).id,
                "order_line": [Command.create(line_values(env, line)) for line in arguments["lines"]],
                **dates_of(env, arguments),
            }
        )
    )
    return order_detail(order)


def lines_of(env, order, ids):
    """The order's parameter and package lines the ids name; another is not found."""
    lines = order._catalog_lines()
    unknown = set(ids) - set(lines.ids)
    if unknown:
        raise OperationRefused(env._("Order %(order)s has no line %(line)s.", order=order.name, line=min(unknown)))
    return lines.browse(ids)


def changed_values(env, line, wanted):
    values = {}
    if "quantity" in wanted:
        values["product_uom_qty"] = wanted["quantity"]
    if "sample_type_id" in wanted:
        values["sample_type_id"] = find_readable(env, MODEL_SAMPLE_TYPE, wanted["sample_type_id"]).id
    if "way_id" in wanted:
        values["parameter_method_id"] = find_readable(env, MODEL_PARAMETER_METHOD, wanted["way_id"]).id
    return values


def changed_text(env, line, wanted):
    """What a changed line will hold."""
    quantity = wanted.get("quantity", line.product_uom_qty)
    sample_type = (
        find_readable(env, MODEL_SAMPLE_TYPE, wanted["sample_type_id"])
        if "sample_type_id" in wanted
        else line.sample_type_id
    )
    way = (
        find_readable(env, MODEL_PARAMETER_METHOD, wanted["way_id"]) if "way_id" in wanted else line.parameter_method_id
    )
    text = f"{quantity:g} × {money(line.order_id, line.price_unit)}, {sample_type.display_name or ''}"
    return f"{text}, {way.display_name}" if way else text


def update_summary(env, arguments):
    order = order_of(env, arguments)
    changed = {item["line_id"]: item for item in arguments.get("change_lines", ())}
    return fields_summary(
        order,
        [
            *(added(env, line) for line in arguments.get("add_lines", ())),
            *(
                change(line_name(line), line_text(line), changed_text(env, line, changed[line.id]))
                for line in lines_of(env, order, list(changed))
            ),
            *(
                change(line_name(line), line_text(line), "")
                for line in lines_of(env, order, arguments.get("remove_line_ids", []))
            ),
            *dates_summary(env, order, arguments),
        ],
    )


@assistant_operation(
    "order.update",
    "Change a draft order, or a claimed order whose quotation is being revised: add parameters and packages found with "
    "catalog.find, change a line's quantity, sample type or way of testing, remove lines, or set the requested date or "
    "the pickup day. Lines are named by the ids order.read gives. A sent quotation is revised first with "
    "order.revise." + NOT_GUESSED,
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "add_lines": {"type": "array", "items": NEW_LINE},
            "change_lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "line_id": {"type": "integer"},
                        "quantity": {"type": "integer", "minimum": 1},
                        "sample_type_id": {"type": "integer"},
                        "way_id": {"type": "integer"},
                    },
                    "required": ["line_id"],
                },
            },
            "remove_line_ids": {"type": "array", "items": {"type": "integer"}},
            **DATES,
        },
        "required": ["order_id"],
        "additionalProperties": False,
    },
    mine_or_confirm,
    summary=update_summary,
    category="priority-orders",
    label=_lt("Changing an order"),
    done_label=_lt("Changed an order"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s was changed; its total is %(total)s.",
        order=done(env, data).name,
        total=money(done(env, data), done(env, data).amount_total),
    ),
)
def update_order(env, arguments):
    order = order_of(env, arguments)
    changed = {item["line_id"]: item for item in arguments.get("change_lines", ())}
    commands = [Command.create(line_values(env, line)) for line in arguments.get("add_lines", ())]
    commands += [
        Command.update(line.id, changed_values(env, line, changed[line.id]))
        for line in lines_of(env, order, list(changed))
    ]
    commands += [Command.delete(line.id) for line in lines_of(env, order, arguments.get("remove_line_ids", []))]
    values = dates_of(env, arguments)
    if commands:
        values["order_line"] = commands
    if not values:
        raise OperationRefused(env._("Nothing to change was given."))
    order.write(values)
    return order_detail(order)


def status_summary(env, arguments, after):
    order = order_of(env, arguments)
    return fields_summary(order, [change(env._("Status"), label(order, "order_status"), after)])


@assistant_operation(
    "order.claim",
    "Claim an unclaimed order of the Sales queue, so it becomes the person's to quote.",
    ORDER_ARGUMENTS,
    TIER_WRITE,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(env._("Salesperson"), order_of(env, arguments).user_id.name, env.user.name),
            change(
                env._("Status"),
                label(order_of(env, arguments), "order_status"),
                selection_label(order_of(env, arguments), "order_status", "claimed"),
            ),
        ],
    ),
    category="priority-orders",
    label=_lt("Claiming an order"),
    done_label=_lt("Claimed an order"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._("Order %s is now yours.", done(env, data).name),
)
def claim_order(env, arguments):
    order = order_of(env, arguments)
    order.action_claim()
    return order_detail(order)


@assistant_operation(
    "order.revise",
    "Start a new revision of an order's sent quotation, so its lines and dates can be changed and the revision sent.",
    ORDER_ARGUMENTS,
    mine_or_confirm,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [change(env._("Quotation"), label(order_of(env, arguments), "quotation_follow_up"), env._("Being revised"))],
    ),
    category="quotations-invoices",
    label=_lt("Revising a quotation"),
    done_label=_lt("Revised a quotation"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The quotation of order %s is being revised; send it again once it is ready.", done(env, data).name
    ),
)
def revise_quotation(env, arguments):
    order = order_of(env, arguments)
    order.action_revise_quotation()
    return order_detail(order)


SEND_ARGUMENTS = {
    "type": "object",
    "properties": {
        "order_id": {"type": "integer"},
        "payment_method": {"type": "string", "enum": list(PAYMENT_METHODS)},
        "advance": {"type": "string", "enum": list(ADVANCE_MODES), "description": "How much is paid in advance"},
        "advance_value": {
            "type": "number",
            "description": "The percentage or the fixed amount of the advance, for those two",
        },
        "balance_due": {"type": "string", "enum": list(BALANCE_DUE), "description": "When the rest is due"},
        "payment_deadline": {"type": "string", "description": "YYYY-MM-DD; the default is kept when left out"},
    },
    "required": ["order_id"],
    "additionalProperties": False,
}
# The order's payment fields the Send quotation dialog sets, by argument.
PAYMENT_FIELDS = {
    "payment_method": "payment_method",
    "advance": "advance_mode",
    "advance_value": "advance_value",
    "balance_due": "balance_due",
}


def payment_choices(env, order, arguments):
    """The payment the quotation asks, from the arguments or else as the order has it; a choice neither gives is
    asked, never filled in."""
    values = {name: arguments[key] for key, name in PAYMENT_FIELDS.items() if key in arguments}
    method = values.get("payment_method", order.payment_method)
    advance = values.get("advance_mode", order.advance_mode)
    if not method or not advance:
        raise OperationRefused(
            env._("Ask the person how the customer pays and how much of it in advance; neither is filled in.")
        )
    if advance == "none" and not env.user.has_group(ALL_ORDERS_GROUP):
        raise OperationRefused(env._("Only the Head of Sales sends a quotation without an advance."))
    if advance in ("percentage", "fixed") and not values.get("advance_value", order.advance_value):
        raise OperationRefused(env._("Ask the person for the advance's percentage or amount."))
    return values


def deadline_of(env, arguments):
    """The payment deadline the person gave, at the end of that day in their time zone."""
    if "payment_deadline" not in arguments:
        return None
    day = date_of(env, arguments["payment_deadline"], "payment_deadline")
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return datetime.combine(day, time(23, 59), tzinfo=zone).astimezone(UTC).replace(tzinfo=None)


def payment_change(env, order, name, value):
    """A payment field of the order the quotation changes, as its label and values read."""
    title = order._fields[name].get_description(env)["string"]
    if name == "advance_value":
        return change(title, str(order.advance_value), str(value))
    return change(title, label(order, name), selection_label(order, name, value))


def send_summary(env, arguments):
    order = order_of(env, arguments)
    values = payment_choices(env, order, arguments)
    wizard = env[MODEL_QUOTATION_SEND].with_context(default_order_id=order.id)
    deadline = deadline_of(env, arguments) or wizard.default_get(["payment_deadline"]).get("payment_deadline")
    return fields_summary(
        order,
        [
            change(env._("Send to"), "", order.partner_id.email or order.partner_id.display_name),
            change(env._("Total"), "", money(order, order.amount_total)),
            *(payment_change(env, order, name, value) for name, value in values.items()),
            deadline
            and change(
                env._("Payment deadline"),
                "",
                spoken_day(env, fields.Datetime.context_timestamp(order, deadline).date()),
            ),
        ],
    )


def sent(env, arguments, data):
    order = done(env, data)
    quotation = order._latest_quotation()
    return env._(
        "Quotation %(code)s of order %(order)s, %(total)s, was sent to %(to)s.",
        code=quotation.code,
        order=order.name,
        total=money(order, quotation.amount_total),
        to=order.partner_id.display_name,
    )


@assistant_operation(
    "quotation.send",
    "Send the quotation of a claimed order to its customer, as the Send quotation dialog does: how the customer pays, "
    "how much in advance and when the rest is due are kept as the order has them unless the person gives them; ask for "
    "any the order lacks. A quotation above the approval thresholds is refused until it is approved.",
    SEND_ARGUMENTS,
    TIER_CONFIRM,
    summary=send_summary,
    category="quotations-invoices",
    label=_lt("Sending a quotation"),
    done_label=_lt("Sent a quotation"),
    available=works_with_orders,
    records=the_order,
    confirmation=sent,
)
def send_quotation(env, arguments):
    order = order_of(env, arguments)
    values = payment_choices(env, order, arguments)
    # The button checks the order and dates it for today's prices before the dialog opens.
    order.with_context(**{QUOTATION_DIALOG: True}).action_send_quotation()
    wizard_values = {"order_id": order.id, **values}
    deadline = deadline_of(env, arguments)
    if deadline:
        wizard_values["payment_deadline"] = deadline
    wizard = env[MODEL_QUOTATION_SEND].with_context(default_order_id=order.id).create(wizard_values)
    wizard.action_send()
    return order_detail(order)


@assistant_operation(
    "quotation.request_approval",
    "Send an order's quotation above the approval thresholds for approval; this is signed on the order by the person.",
    ORDER_ARGUMENTS,
    TIER_SIGN,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [change(env._("Approval"), label(order_of(env, arguments), "quotation_approval"), env._("Requested"))],
    ),
    category="quotations-invoices",
    label=_lt("Opening the approval of a quotation"),
    done_label=_lt("Opened the approval of a quotation"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._("Request the approval on order %s.", done(env, data).name),
)
def request_approval(env, arguments):
    order = order_of(env, arguments)
    return {"id": order.id, "model": order._name, "approval": label(order, "quotation_approval")}


@assistant_operation(
    "quotation.record_agreement",
    "Record the reference of the customer's written agreement to the current revision of an order's quotation, when "
    "previous payments cover it.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "reference": {"type": "string", "description": "Where the customer agreed, such as an e-mail or a call"},
        },
        "required": ["order_id", "reference"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(env._("Quotation"), label(order_of(env, arguments), "quotation_follow_up"), env._("Accepted")),
            change(env._("Customer's agreement"), "", arguments["reference"]),
        ],
    ),
    category="quotations-invoices",
    label=_lt("Recording the customer's agreement"),
    done_label=_lt("Recorded the customer's agreement"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The customer's agreement to the quotation of order %(order)s is recorded; the quotation is %(status)s.",
        order=done(env, data).name,
        status=label(done(env, data)._latest_quotation(), "status"),
    ),
)
def record_agreement(env, arguments):
    order = order_of(env, arguments)
    order.action_record_quotation_agreement(arguments["reference"])
    return order_detail(order)


@assistant_operation(
    "order.confirm",
    "Confirm a claimed order whose quotation the customer accepted, which creates its test request for the laboratory. "
    "The laboratory's refusal is returned as it is.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: status_summary(
        env, arguments, selection_label(order_of(env, arguments), "order_status", "confirmed")
    ),
    category="priority-orders",
    label=_lt("Confirming an order"),
    done_label=_lt("Confirmed an order"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s is %(status)s; results are expected by %(date)s.",
        order=done(env, data).name,
        status=label(done(env, data), "order_status"),
        date=spoken_day(env, done(env, data).committed_date),
    ),
)
def confirm_order(env, arguments):
    order = order_of(env, arguments)
    order.action_confirm_order()
    return order_detail(order)


@assistant_operation(
    "order.change_date",
    "Change the expected return date of a confirmed order, recorded with how the customer agreed to the new date.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "new_date": {"type": "string", "description": "YYYY-MM-DD"},
            "customer_confirmation": {"type": "string", "description": "How the customer agreed, such as a call"},
        },
        "required": ["order_id", "new_date", "customer_confirmation"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(
                env._("Expected return date"),
                spoken_day(env, order_of(env, arguments).committed_date),
                spoken_day(env, date_of(env, arguments["new_date"], "new_date")),
            ),
            change(env._("Customer's confirmation"), "", arguments["customer_confirmation"]),
        ],
    ),
    category="priority-orders",
    label=_lt("Changing an expected return date"),
    done_label=_lt("Changed an expected return date"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The expected return date of order %(order)s is now %(date)s.",
        order=done(env, data).name,
        date=spoken_day(env, done(env, data).committed_date),
    ),
)
def change_date(env, arguments):
    order = order_of(env, arguments)
    if order.order_status != "confirmed" or not order.test_request_id:
        raise OperationRefused(env._("Only a confirmed order's expected return date is changed."))
    env[MODEL_COMMITTED_DATE_CHANGE].create(
        {
            "request_id": order.test_request_id.id,
            "new_date": date_of(env, arguments["new_date"], "new_date"),
            "confirmation": arguments["customer_confirmation"],
        }
    )
    return order_detail(order)


@assistant_operation(
    "order.start_collection",
    "Start the sample collection of a confirmed order: the appointment agreed with the customer goes to the queue of "
    "sample delivery staff, at the customer's address unless another was agreed. Ask for the appointment.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "appointment": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
            "address": {"type": "string", "description": "Only when another place than the customer's was agreed"},
            "duration_minutes": {"type": "integer", "minimum": 1},
        },
        "required": ["order_id", "appointment"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(env._("Collection appointment"), "", arguments["appointment"]),
            change(
                env._("Collection address"),
                "",
                arguments.get("address")
                or env[MODEL_COLLECTION_START]
                .with_context(default_order_id=arguments["order_id"])
                .default_get(["address"])
                .get("address"),
            ),
            "duration_minutes" in arguments
            and change(env._("Duration (minutes)"), "", str(arguments["duration_minutes"])),
        ],
    ),
    category="priority-orders",
    label=_lt("Starting a sample collection"),
    done_label=_lt("Started a sample collection"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The collection of order %(order)s, %(when)s, waits in the queue of sample delivery staff.",
        order=done(env, data).name,
        when=spoken_time(env, moment_of(env, arguments["appointment"])),
    ),
)
def start_collection(env, arguments):
    order = order_of(env, arguments)
    values = {"order_id": order.id, "appointment": moment_of(env, arguments["appointment"])}
    if arguments.get("address"):
        values["address"] = arguments["address"]
    if "duration_minutes" in arguments:
        values["duration_minutes"] = arguments["duration_minutes"]
    env[MODEL_COLLECTION_START].with_context(default_order_id=order.id).create(values).action_start()
    return order_detail(order)


@assistant_operation(
    "order.cancel",
    "Cancel an order before its samples are collected, with the reason, which is kept as a note on the order. A "
    "collected or finished order is refused as MediLab refuses it.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "reason": {"type": "string"},
        },
        "required": ["order_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(
                env._("Status"),
                label(order_of(env, arguments), "order_status"),
                selection_label(order_of(env, arguments), "order_status", "cancelled"),
            ),
            change(env._("Reason"), "", arguments["reason"]),
        ],
    ),
    category="priority-orders",
    label=_lt("Cancelling an order"),
    done_label=_lt("Cancelled an order"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s is %(status)s.", order=done(env, data).name, status=label(done(env, data), "order_status")
    ),
)
def cancel_order(env, arguments):
    reason = arguments["reason"].strip()
    if not reason:
        raise OperationRefused(env._("Ask the person why the order is cancelled."))
    order = order_of(env, arguments)
    order.action_sales_cancel()
    order.message_post(body=reason, message_type="comment", subtype_xmlid="mail.mt_note")
    return order_detail(order)


def priority_summary(env, arguments, after):
    order = order_of(env, arguments)
    return fields_summary(order, [change(env._("Priority request"), label(order, "priority_request"), after)])


@assistant_operation(
    "order.check_priority",
    "Check what meeting the requested date of an order's priority request does to the laboratory's work, and keep "
    "the answer on the order.",
    ORDER_ARGUMENTS,
    mine_or_confirm,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(
                env._("Schedule impact"),
                label(order_of(env, arguments), "priority_impact"),
                env._("Checked again"),
            )
        ],
    ),
    category="priority-orders",
    label=_lt("Checking a priority request"),
    done_label=_lt("Checked a priority request"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The priority request of order %(order)s was checked: %(impact)s.",
        order=done(env, data).name,
        impact=label(done(env, data), "priority_impact"),
    ),
)
def check_priority(env, arguments):
    order = order_of(env, arguments)
    order.action_check_priority()
    return order_detail(order)


@assistant_operation(
    "order.request_priority_review",
    "Ask the Lab Head to review the changes meeting an order's requested date makes, when the check says it needs a "
    "review.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [change(env._("Priority review"), label(order_of(env, arguments), "priority_review_status"), env._("Waiting"))],
    ),
    category="priority-orders",
    label=_lt("Asking for a priority review"),
    done_label=_lt("Asked for a priority review"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The Lab Head's review of the priority request of order %(order)s is %(status)s.",
        order=done(env, data).name,
        status=label(done(env, data), "priority_review_status"),
    ),
)
def request_priority_review(env, arguments):
    order = order_of(env, arguments)
    order.action_request_priority_review()
    return order_detail(order)


def priority_decided(env, arguments, data):
    order = done(env, data)
    if order.priority_request == "accepted":
        return env._(
            "The priority request of order %(order)s is accepted; results are expected by %(date)s.",
            order=order.name,
            date=spoken_day(env, order.committed_date),
        )
    return env._(
        "The schedule changed since it was checked, so the priority request of order %s was not accepted.", order.name
    )


@assistant_operation(
    "order.accept_priority",
    "Accept an order's priority request after the schedule is checked once more; when the schedule changed it is not "
    "accepted and the new answer is kept on the order.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: priority_summary(
        env, arguments, selection_label(order_of(env, arguments), "priority_request", "accepted")
    ),
    category="priority-orders",
    label=_lt("Accepting a priority request"),
    done_label=_lt("Accepted a priority request"),
    available=works_with_orders,
    records=the_order,
    confirmation=priority_decided,
)
def accept_priority(env, arguments):
    order = order_of(env, arguments)
    order.action_accept_priority()
    return order_detail(order)


@assistant_operation(
    "order.decline_priority",
    "Decline an order's priority request; the schedule stays as it is and the surcharge goes.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: priority_summary(
        env, arguments, selection_label(order_of(env, arguments), "priority_request", "declined")
    ),
    category="priority-orders",
    label=_lt("Declining a priority request"),
    done_label=_lt("Declined a priority request"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The priority request of order %(order)s is %(status)s.",
        order=done(env, data).name,
        status=label(done(env, data), "priority_request"),
    ),
)
def decline_priority(env, arguments):
    order = order_of(env, arguments)
    order.action_decline_priority()
    return order_detail(order)


@assistant_operation(
    "order.offer_earliest_date",
    "Put the earliest date the laboratory can meet, from the priority check, as an order's requested date, for the "
    "customer to agree.",
    ORDER_ARGUMENTS,
    mine_or_confirm,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [
            change(
                env._("Requested date"),
                spoken_day(env, order_of(env, arguments).requested_date),
                spoken_day(env, order_of(env, arguments).priority_earliest_date),
            )
        ],
    ),
    category="priority-orders",
    label=_lt("Offering the earliest date"),
    done_label=_lt("Offered the earliest date"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The requested date of order %(order)s is now %(date)s.",
        order=done(env, data).name,
        date=spoken_day(env, done(env, data).requested_date),
    ),
)
def offer_earliest_date(env, arguments):
    order = order_of(env, arguments)
    order.action_offer_earliest_date()
    return order_detail(order)


@assistant_operation(
    "order.check_feasibility",
    "Check a confirmed order's two feasibility answers again, after the laboratory's setup changed.",
    ORDER_ARGUMENTS,
    mine_or_confirm,
    summary=lambda env, arguments: fields_summary(
        order_of(env, arguments),
        [change(env._("Can be performed"), label(order_of(env, arguments), "can_perform"), env._("Checked again"))],
    ),
    category="priority-orders",
    label=_lt("Checking an order again"),
    done_label=_lt("Checked an order again"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s was checked again: can be performed %(perform)s, in time %(time)s.",
        order=done(env, data).name,
        perform=label(done(env, data), "can_perform") or "-",
        time=label(done(env, data), "in_time") or "-",
    ),
)
def check_feasibility(env, arguments):
    order = order_of(env, arguments)
    order.action_check_feasibility_again()
    return order_detail(order)
