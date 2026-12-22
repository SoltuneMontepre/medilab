"""The assistant's changes to E-commerce orders, made by the methods the order form's buttons and dialogs call. Creating
an order or editing a draft of the person's own is a write; every other change asks them first, and one the buttons
would refuse is never offered."""

from datetime import UTC, datetime, time
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.fields import Command, Domain
from odoo.tools.misc import format_amount, format_date
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import (
    ADVANCE_MODES,
    BALANCE_DUE,
    COLLECTION_PICKUP,
    COLLECTION_PLACES,
    COLLECTION_TIMES,
    MODEL_COLLECTION_START,
    MODEL_ORDER,
    MODEL_ORDER_DISCOUNT,
    MODEL_ORDER_LINE,
    MODEL_PRODUCT,
    MODEL_QUOTATION_SEND,
    QUOTATION_DIALOG,
)
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations import order_checks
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
from odoo.addons.sol_assistant.services.summaries import (
    LINE_ADDED,
    LINE_CHANGED,
    LINE_REMOVED,
    change,
    fields_summary,
    line,
    selection_label,
    warning,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_COMMITTED_DATE_CHANGE,
    MODEL_CUSTOMER,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
)

_lt = LazyTranslate(__name__)

USES = [(MODEL_COLLECTION_START, "_pickup_appointment")]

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
DETAILS = {
    "requested_date": {"type": "string", "description": "YYYY-MM-DD, the date the customer wants the results"},
    "collect_samples_at": {
        "type": "string",
        "enum": list(COLLECTION_PLACES),
        "description": "Where the samples are collected. customer_site: MediLab's staff go to the customer and pick "
        "the samples up there, a pickup, as in 'we collect the samples at the customer' or 'pick them up at their "
        "site'; laboratory: the customer brings or sends the samples to the laboratory, a drop-off, as in 'they bring "
        "them to us'",
    },
    "pickup_address": {"type": "string", "description": "Where the samples are picked up, for a pickup"},
    "pickup_day": {
        "type": "string",
        "description": "YYYY-MM-DD, the day agreed for the samples to be picked up or brought in; the expected return "
        "date counts from it. When the person leaves the day to MediLab, such as 'the earliest is fine', pass the "
        "day order.earliest_pickup answers",
    },
    "collection_time": {
        "type": "string",
        "enum": list(COLLECTION_TIMES),
        "description": "The part of the day the customer prefers for the pickup or the drop-off",
    },
    "collection_note": {"type": "string", "description": "What the customer tells collection staff"},
}
PAYMENT_ARGUMENTS = {
    "advance": {
        "type": "string",
        "enum": list(ADVANCE_MODES),
        "description": "How much is paid in advance, only when the person says it",
    },
    "advance_value": {
        "type": "number",
        "description": "The percentage, such as 50, or the fixed amount of the advance, for those two",
    },
    "balance_due": {
        "type": "string",
        "enum": list(BALANCE_DUE),
        "description": "When the rest is due, only when the person says it",
    },
}
PAYMENT_NOT_GUESSED = (
    " Pass only the payment terms the person gives, such as 50% in advance; one they did not say, such as "
    "when the rest is due, is left out and stays as the order has it. A percentage given with the quotation or the "
    "payment, such as 'báo giá 10%' or '10% PayOS', is the advance; it is a discount only when the person says so, "
    "such as 'giảm 10%' or '10% off'. A way of paying the person names, such as PayOS or a bank transfer, needs no "
    "argument and no question: the customer chooses it when paying the quotation's payment request."
)
# The order's payment fields the Send quotation dialog sets, by argument.
PAYMENT_FIELDS = {
    "advance": "advance_mode",
    "advance_value": "advance_value",
    "balance_due": "balance_due",
}
NOT_GUESSED = (
    " Ask the person for the customer, each item's sample type and quantity, how the samples reach the laboratory, "
    "and any date or address they did not give; never fill one in."
)


def mine_or_confirm(env, arguments):
    """A change to the lines or dates of a draft of the person's own is a write; a discount, or a change to another
    person's order, asks them first."""
    if "discount" in arguments:
        return TIER_CONFIRM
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


def appointment_of(env, order, arguments):
    """The collection appointment the person gave; for a day alone, or none, the first working time of that day, or of
    the pickup day, in the part of the day the customer prefers, as the Start sample collection dialog proposes it."""
    text = arguments.get("appointment")
    starts = env[MODEL_COLLECTION_START].with_context(default_order_id=order.id)
    if text and ":" in text:
        return moment_of(env, text)
    if text:
        appointment = starts._pickup_appointment(date_of(env, text, "appointment"), order.sudo().collection_time)
    else:
        appointment = starts.default_get(["order_id", "appointment"]).get("appointment")
    if not appointment:
        raise OperationRefused(env._("Ask the person for the collection appointment's day and time."))
    return fields.Datetime.to_datetime(appointment)


def spoken_day(env, value):
    return format_date(env, value) if value else ""


def details_of(env, arguments):
    """The order's dates and sample collection the arguments set."""
    values = {}
    if "requested_date" in arguments:
        values["requested_date"] = date_of(env, arguments["requested_date"], "requested_date")
    if "collect_samples_at" in arguments:
        values["collection_method"] = COLLECTION_PLACES[arguments["collect_samples_at"]]
    if "pickup_address" in arguments:
        values["collection_address"] = arguments["pickup_address"].strip()
    if "pickup_day" in arguments:
        values["expected_collection_date"] = date_of(env, arguments["pickup_day"], "pickup_day")
    if "collection_time" in arguments:
        values["collection_time"] = arguments["collection_time"]
    if "collection_note" in arguments:
        values["collection_note"] = arguments["collection_note"].strip() or False
    return values


def order_field(env, name):
    """An order's field as the order form labels it."""
    return env[MODEL_ORDER]._fields[name].get_description(env)["string"]


def details_summary(env, order, arguments):
    values = details_of(env, arguments)
    return [
        "collection_method" in values
        and change(
            order_field(env, "collection_method"),
            label(order, "collection_method"),
            selection_label(env[MODEL_ORDER], "collection_method", values["collection_method"]),
        ),
        "collection_address" in values
        and change(order_field(env, "collection_address"), order.collection_address, values["collection_address"]),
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
        "collection_time" in values
        and change(
            order_field(env, "collection_time"),
            label(order, "collection_time"),
            selection_label(env[MODEL_ORDER], "collection_time", values["collection_time"]),
        ),
        "collection_note" in values
        and change(order_field(env, "collection_note"), order.collection_note or "", values["collection_note"] or ""),
    ]


def payment_values(env, order, arguments):
    """The payment fields the arguments change, as the Send quotation dialog writes them on the order, refused as it
    refuses them; a value the order already has is left out, and an advance's value goes with its new kind."""
    values = {
        name: arguments[key]
        for key, name in PAYMENT_FIELDS.items()
        if key in arguments and arguments[key] != order[name]
    }
    if "advance_mode" in values and "advance_value" in arguments:
        values["advance_value"] = arguments["advance_value"]
    mode = values.get("advance_mode", order.advance_mode)
    value = values.get("advance_value", order.advance_value)
    if values.keys() & {"advance_mode", "advance_value"}:
        if mode == "percentage" and not 0 < value <= 100:
            raise OperationRefused(env._("The advance percentage must be above 0 and at most 100."))
        if mode == "fixed" and value <= 0:
            raise OperationRefused(env._("The advance amount must be above 0."))
    return values


def advance_text(order, mode, value):
    """The advance's percentage or amount as the person says it."""
    if mode == "percentage":
        return f"{value:g}%"
    if mode == "fixed":
        return money(order, value)
    return ""


def payment_change(env, order, name, value, values):
    """A payment field of the order the change sets, as its label and values read."""
    if name == "advance_value":
        mode = values.get("advance_mode", order.advance_mode)
        return change(
            env._("Advance amount") if mode == "fixed" else env._("Advance (%)"),
            advance_text(order, order.advance_mode, order.advance_value),
            advance_text(order, mode, value),
        )
    return change(order_field(env, name), label(order, name), selection_label(order, name, value))


def payment_summary(env, order, arguments):
    values = payment_values(env, order, arguments)
    return [payment_change(env, order, name, value, values) for name, value in values.items()]


def pickup_address_summary(env, order, arguments):
    """The customer's address a pickup starts at, when the change names no address and the order has none."""
    if COLLECTION_PLACES.get(arguments.get("collect_samples_at")) != COLLECTION_PICKUP or "pickup_address" in arguments:
        return []
    if order.collection_address or not order.customer_id:
        return []
    address = order.customer_id._display_address(without_name=True)
    return [address and change(order_field(env, "collection_address"), "", address)]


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


def line_field(env, name):
    """An order line's field as the order form labels it."""
    return env[MODEL_ORDER_LINE]._fields[name].get_description(env)["string"]


def added(env, new, way=""):
    """A new line: what it orders, on which sample type and how many, at today's catalog price, and the way of testing
    it is given, as the form shows it."""
    item = item_of(env, new)
    return line(
        LINE_ADDED,
        item.display_name,
        [
            change(
                line_field(env, "sample_type_id"),
                "",
                find_readable(env, MODEL_SAMPLE_TYPE, new["sample_type_id"]).display_name,
            ),
            change(line_field(env, "product_uom_qty"), "", str(new["quantity"])),
            change(line_field(env, "price_unit"), "", format_amount(env, item.list_price, item.currency_id)),
            (new.get("way_id") or way)
            and change(
                line_field(env, "parameter_method_id"),
                "",
                find_readable(env, MODEL_PARAMETER_METHOD, new["way_id"]).display_name if new.get("way_id") else way,
            ),
        ],
    )


def line_name(order_line):
    return f"{order_line.product_id.display_name}, {order_line.sample_type_id.display_name or ''}"


def lines_given(env, arguments):
    if not arguments["lines"]:
        raise OperationRefused(env._("An order needs at least one parameter or package: ask the person which."))
    return arguments["lines"]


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
            **DETAILS,
        },
        "required": ["customer_id", "lines"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    summary=lambda env, arguments: (
        order_checks.may_create(env)
        or fields_summary(
            env[MODEL_ORDER],
            [
                change(
                    env._("Customer"), "", find_readable(env, MODEL_CUSTOMER, arguments["customer_id"]).display_name
                ),
                *details_summary(env, env[MODEL_ORDER], arguments),
            ],
            lines=[added(env, new) for new in lines_given(env, arguments)],
        )
    ),
    category="priority-orders",
    label=_lt("Creating an order"),
    done_label=_lt("Created an order"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s was created for %(customer)s, %(total)s.",
        order=done(env, data).name,
        customer=done(env, data).customer_id.name,
        total=money(done(env, data), done(env, data).amount_total),
    ),
)
def create_order(env, arguments):
    lines = lines_given(env, arguments)
    partner = customer_partner(env, arguments["customer_id"])
    customer = find_readable(env, MODEL_CUSTOMER, arguments["customer_id"])
    order = (
        env[MODEL_ORDER]
        .with_context(medilab_sales_order=True)
        .create(
            {
                "customer_id": partner.id,
                "partner_id": (customer.default_contact_id or partner).id,
                "order_line": [Command.create(line_values(env, new)) for new in lines],
                **details_of(env, arguments),
            }
        )
    )
    return order_detail(order)


def lines_of(env, order, ids, parts=False):
    """The order's parameter and package lines the ids name, and with `parts` the parameters inside its packages;
    another is not found."""
    lines = order._catalog_lines() | (order.order_line._way_lines() if parts else order.order_line.browse())
    unknown = set(ids) - set(lines.ids)
    if unknown:
        raise OperationRefused(env._("Order %(order)s has no line %(line)s.", order=order.name, line=min(unknown)))
    return lines.browse(ids)


def changed_values(env, order_line, wanted):
    if order_line._is_package_part() and wanted.keys() - {"line_id", "way_id"}:
        raise OperationRefused(env._("Only the way of testing of a package's parameter is changed on its own line."))
    values = {}
    if "quantity" in wanted:
        values["product_uom_qty"] = wanted["quantity"]
    if "sample_type_id" in wanted:
        values["sample_type_id"] = find_readable(env, MODEL_SAMPLE_TYPE, wanted["sample_type_id"]).id
    if "way_id" in wanted:
        values["parameter_method_id"] = find_readable(env, MODEL_PARAMETER_METHOD, wanted["way_id"]).id
    return values


def changed(env, order_line, wanted, way=None):
    """A changed line: each of its quantity, sample type and way of testing the change sets, before and after, and the
    way of testing MediLab gives it when the change does not name one."""
    before = order_line.parameter_method_id.display_name or ""
    return line(
        LINE_CHANGED,
        line_name(order_line),
        [
            "quantity" in wanted
            and change(line_field(env, "product_uom_qty"), f"{order_line.product_uom_qty:g}", str(wanted["quantity"])),
            "sample_type_id" in wanted
            and change(
                line_field(env, "sample_type_id"),
                order_line.sample_type_id.display_name,
                find_readable(env, MODEL_SAMPLE_TYPE, wanted["sample_type_id"]).display_name,
            ),
            "way_id" in wanted
            and change(
                line_field(env, "parameter_method_id"),
                before,
                find_readable(env, MODEL_PARAMETER_METHOD, wanted["way_id"]).display_name,
            ),
            "way_id" not in wanted
            and way is not None
            and way != before
            and change(line_field(env, "parameter_method_id"), before, way),
        ],
    )


def removed(env, order_line):
    return line(
        LINE_REMOVED,
        line_name(order_line),
        [
            change(line_field(env, "product_uom_qty"), f"{order_line.product_uom_qty:g}", ""),
            change(line_field(env, "price_unit"), money(order_line.order_id, order_line.price_unit), ""),
        ],
    )


def update_values(env, order, arguments):
    """The order's values the change writes, as the order form writes them."""
    wanted = {item["line_id"]: item for item in arguments.get("change_lines", ())}
    commands = [Command.create(line_values(env, new)) for new in arguments.get("add_lines", ())]
    commands += [
        Command.update(order_line.id, changed_values(env, order_line, wanted[order_line.id]))
        for order_line in lines_of(env, order, list(wanted), parts=True)
    ]
    commands += [
        Command.delete(order_line.id) for order_line in lines_of(env, order, arguments.get("remove_line_ids", []))
    ]
    values = {**details_of(env, arguments), **payment_values(env, order, arguments)}
    if values.get("collection_method") == COLLECTION_PICKUP and "collection_address" not in values:
        if not order.collection_address:
            # A pickup at the customer's starts at their address, as a portal order does.
            values["collection_address"] = order._prefilled_address(order.browse())
    if commands:
        values["order_line"] = commands
    if not values and "discount" not in arguments:
        raise OperationRefused(env._("Nothing to change was given."))
    return values


# The Discount button's choices, by argument.
DISCOUNT_TYPES = {"every_line": "sol_discount", "whole_quotation": "so_discount"}


def discount_text(env, discount):
    where = env._("on every line") if discount["on"] == "every_line" else env._("on the whole quotation")
    return f"{discount['percent']:g}% {where}"


def give_discount(env, order, discount):
    """Take the percentage off every line or off the whole quotation, as the Discount button's dialog does; the button
    is there only before the quotation is sent, to whoever may change the order."""
    if order.state != "draft" or order.locked or not order.order_can_edit:
        raise OperationRefused(
            env._("A discount is given on a draft quotation the person may change; revise it first.")
        )
    if not 0 < discount["percent"] <= 100:
        raise OperationRefused(env._("A discount is a percentage above 0 and at most 100."))
    env[MODEL_ORDER_DISCOUNT].create(
        {
            "sale_order_id": order.id,
            "discount_type": DISCOUNT_TYPES[discount["on"]],
            "discount_percentage": discount["percent"] / 100,
        }
    ).action_apply_discount()


def change_order(env, order, arguments):
    values = update_values(env, order, arguments)
    if values:
        order.write(values)
    if "discount" in arguments:
        give_discount(env, order, arguments["discount"])


def update_summary(env, arguments):
    """The lines, values and total the change gives the order, found by making it and undoing it, with why a line's
    default way of testing is unavailable."""
    order = order_of(env, arguments)
    wanted = {item["line_id"]: item for item in arguments.get("change_lines", ())}
    changing = lines_of(env, order, list(wanted), parts=True)
    before = order.order_line
    total = order.amount_total
    after = {}

    def steps():
        change_order(env, order, arguments)
        new = (order._catalog_lines() - before).sorted("id")
        after["added"] = [order_line.parameter_method_id.display_name or "" for order_line in new]
        after["ways"] = {order_line.id: order_line.parameter_method_id.display_name or "" for order_line in changing}
        after["notices"] = [
            order_line.default_way_notice for order_line in new | changing if order_line.default_way_notice
        ]
        after["total"] = order.amount_total

    order_checks.rehearse(env, steps)
    added_ways = after["added"] + [""] * len(arguments.get("add_lines", ()))
    return fields_summary(
        order,
        [
            *details_summary(env, order, arguments),
            *pickup_address_summary(env, order, arguments),
            *payment_summary(env, order, arguments),
            "discount" in arguments and change(env._("Discount"), "", discount_text(env, arguments["discount"])),
            after["total"] != total and change(env._("Total"), money(order, total), money(order, after["total"])),
        ],
        lines=[
            *(added(env, new, way) for new, way in zip(arguments.get("add_lines", ()), added_ways, strict=False)),
            *(
                changed(env, order_line, wanted[order_line.id], after["ways"].get(order_line.id))
                for order_line in changing
            ),
            *(removed(env, order_line) for order_line in lines_of(env, order, arguments.get("remove_line_ids", []))),
        ],
        warnings=[warning(notice) for notice in dict.fromkeys(after["notices"])],
    )


@assistant_operation(
    "order.update",
    "Change a draft order, or a claimed order whose quotation is being revised, with every change the person asks of "
    "it in ONE call: add parameters and packages found with catalog.find, change a line's quantity, sample type or way "
    "of testing, choose the way of testing of a package's parameter by its line_id, remove lines, give a discount on "
    "every line or on the whole quotation, set the requested date, how the samples reach the laboratory, the pickup "
    "address, the pickup or drop-off day, the preferred part of the day and the note for collection staff, and how the "
    "customer pays, the advance as a percentage or an amount, and when the rest is due. A date the customer agrees to "
    "for the results, such as 'fine, 24 December', is the requested date; the expected return date is MediLab's, "
    "counted from the pickup day, and is never set. A pickup with no address given starts at the customer's address. "
    "Lines and the ways to choose are named by the ids order.read gives; a way of testing is chosen only when the "
    "person names it. Sending the quotation is quotation.send, called after this in the same round. A sent quotation "
    "is revised first with order.revise." + NOT_GUESSED + PAYMENT_NOT_GUESSED,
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
            **PAYMENT_ARGUMENTS,
            "discount": {
                "type": "object",
                "properties": {
                    "percent": {"type": "number", "description": "The percentage taken off, such as 10"},
                    "on": {"type": "string", "enum": list(DISCOUNT_TYPES)},
                },
                "required": ["percent", "on"],
                "additionalProperties": False,
            },
            **DETAILS,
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
    change_order(env, order, arguments)
    return order_detail(order)


def confirm_summary(env, arguments):
    """The order's status once confirmed, with the laboratory's answer that does not refuse it, to acknowledge."""
    order = order_of(env, arguments)
    answer = order_checks.may_confirm(env, order)
    return fields_summary(
        order,
        [change(env._("Status"), label(order, "order_status"), selection_label(order, "order_status", "confirmed"))],
        warnings=answer and [warning(env._("%s The order is confirmed with this warning on it.", answer), True)],
    )


@assistant_operation(
    "order.claim",
    "Claim an unclaimed order of the Sales queue, so it becomes the person's to quote.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.may_claim(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(env._("Salesperson"), order_of(env, arguments).user_id.name, env.user.name),
                change(
                    env._("Status"),
                    label(order_of(env, arguments), "order_status"),
                    selection_label(order_of(env, arguments), "order_status", "claimed"),
                ),
            ],
        )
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
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.may_revise(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Quotation"), label(order_of(env, arguments), "quotation_follow_up"), env._("Being revised")
                )
            ],
        )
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
        **PAYMENT_ARGUMENTS,
        "payment_deadline": {"type": "string", "description": "YYYY-MM-DD; the default is kept when left out"},
    },
    "required": ["order_id"],
    "additionalProperties": False,
}


def payment_choices(env, order, arguments):
    """The payment the quotation asks, from the arguments or else as the order has it; a choice neither gives is
    asked, never filled in."""
    values = payment_values(env, order, arguments)
    advance = values.get("advance_mode", order.advance_mode)
    if not advance:
        raise OperationRefused(env._("Ask the person how much of it the customer pays in advance; it is not filled in."))
    if advance in ("percentage", "fixed") and not values.get("advance_value", order.advance_value):
        raise OperationRefused(env._("Ask the person for the advance's percentage or amount."))
    return values


def deadline_of(env, order, arguments):
    """The payment deadline the person gave, at the end of that day in their time zone, or else the one the Send
    quotation dialog proposes."""
    if "payment_deadline" not in arguments:
        wizard = env[MODEL_QUOTATION_SEND].with_context(default_order_id=order.id)
        return fields.Datetime.to_datetime(wizard.default_get(["order_id", "payment_deadline"]).get("payment_deadline"))
    day = date_of(env, arguments["payment_deadline"], "payment_deadline")
    if day is None:
        raise OperationRefused(env._("The %s must be written as YYYY-MM-DD.", "payment_deadline"))
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return datetime.combine(day, time(23, 59), tzinfo=zone).astimezone(UTC).replace(tzinfo=None)


def send_summary(env, arguments):
    order = order_of(env, arguments)
    values = payment_choices(env, order, arguments)
    deadline = deadline_of(env, order, arguments)
    total = order.amount_total
    sent_total = order_checks.may_send(env, order, values, deadline)
    return fields_summary(
        order,
        [
            change(env._("Send to"), "", order.partner_id.email or order.partner_id.display_name),
            change(env._("Total"), money(order, total) if sent_total != total else "", money(order, sent_total)),
            *(payment_change(env, order, name, value, values) for name, value in values.items()),
            deadline
            and change(
                env._("Payment deadline"),
                "",
                spoken_day(env, fields.Datetime.context_timestamp(order, deadline).date()),
            ),
        ],
        warnings=[warning(env._("The quotation is dated today, so its lines take today's catalog prices."))]
        if sent_total != total
        else [],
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
    "any the order lacks. When the person also changes the order, order.update makes those changes first, in the same "
    "round. A first quotation is dated the day it is sent, so its lines take that day's catalog prices. A quotation "
    "above the approval thresholds is refused until it is approved." + PAYMENT_NOT_GUESSED,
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
    wizard_values = {"order_id": order.id, "payment_deadline": deadline_of(env, order, arguments), **values}
    wizard = env[MODEL_QUOTATION_SEND].with_context(default_order_id=order.id).create(wizard_values)
    wizard.action_send()
    return order_detail(order)


@assistant_operation(
    "quotation.request_approval",
    "Ask for the approval of an order's quotation whose discount or total is above the approval thresholds: the first "
    "time, after the Head of Sales declined it, or after a change beyond what was approved. The Head of Sales signs it.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.rehearse(env, order_of(env, arguments).action_request_approval)
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Approval"),
                    label(order_of(env, arguments), "quotation_approval"),
                    selection_label(order_of(env, arguments), "quotation_approval", "requested"),
                )
            ],
        )
    ),
    category="quotations-invoices",
    label=_lt("Requesting the approval of a quotation"),
    done_label=_lt("Requested the approval of a quotation"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The quotation of order %(order)s waits for the approval of %(role)s.",
        order=done(env, data).name,
        role=done(env, data).approval_waiting_for or env._("the Head of Sales"),
    ),
)
def request_approval(env, arguments):
    order = order_of(env, arguments)
    order.action_request_approval()
    return order_detail(order)


@assistant_operation(
    "quotation.record_agreement",
    "Record the reference of the customer's written agreement to a sent revision of an order's quotation whose "
    "advance the payments made before already cover. A first quotation, or a revision with more to pay, is accepted "
    "when its advance is paid: record the payment with payment.record instead.",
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
    summary=lambda env, arguments: (
        order_checks.may_record_agreement(env, order_of(env, arguments), arguments["reference"])
        or fields_summary(
            order_of(env, arguments),
            [
                change(env._("Quotation"), label(order_of(env, arguments), "quotation_follow_up"), env._("Accepted")),
                change(env._("Customer's agreement"), "", arguments["reference"]),
            ],
        )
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
    summary=confirm_summary,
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
    summary=lambda env, arguments: (
        order_checks.may_change_date(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Expected return date"),
                    spoken_day(env, order_of(env, arguments).committed_date),
                    spoken_day(env, date_of(env, arguments["new_date"], "new_date")),
                ),
                change(env._("Customer's confirmation"), "", arguments["customer_confirmation"]),
            ],
        )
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
    order_checks.may_change_date(env, order)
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
    "Start the sample collection of a confirmed order: the appointment goes to the queue of sample delivery staff, at "
    "the customer's address unless another was agreed. With no appointment it is the first working time of the "
    "order's pickup day, and with only a day the first working time of that day, in the part of the day the customer "
    "prefers, as the Start sample collection dialog proposes; give a time only when the person says one.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "appointment": {
                "type": "string",
                "description": "YYYY-MM-DD HH:MM in the person's time zone, or YYYY-MM-DD when they gave only the day",
            },
            "address": {"type": "string", "description": "Only when another place than the customer's was agreed"},
            "duration_minutes": {"type": "integer", "minimum": 1},
        },
        "required": ["order_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.may_start_collection(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Collection appointment"),
                    "",
                    spoken_time(env, appointment_of(env, order_of(env, arguments), arguments)),
                ),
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
        )
    ),
    category="priority-orders",
    label=_lt("Starting a sample collection"),
    done_label=_lt("Started a sample collection"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "The collection of order %(order)s, %(when)s, waits in the queue of sample delivery staff.",
        order=done(env, data).name,
        when=spoken_time(env, appointment_of(env, done(env, data), arguments)),
    ),
)
def start_collection(env, arguments):
    order = order_of(env, arguments)
    values = {"order_id": order.id, "appointment": appointment_of(env, order, arguments)}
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
    summary=lambda env, arguments: (
        order_checks.may_cancel(env, order_of(env, arguments), arguments["reason"])
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Status"),
                    label(order_of(env, arguments), "order_status"),
                    selection_label(order_of(env, arguments), "order_status", "cancelled"),
                ),
                change(env._("Reason"), "", arguments["reason"]),
            ],
        )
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
    order = order_of(env, arguments)
    order_checks.may_cancel(env, order, arguments["reason"])
    order.action_sales_cancel()
    order.message_post(body=arguments["reason"].strip(), message_type="comment", subtype_xmlid="mail.mt_note")
    return order_detail(order)


def priority_summary(env, arguments, after):
    order = order_of(env, arguments)
    return fields_summary(order, [change(env._("Priority request"), label(order, "priority_request"), after)])


@assistant_operation(
    "order.check_priority",
    "Check what meeting the requested date of an order's priority request does to the laboratory's work, and keep "
    "the answer on the order.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.may_check_priority(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Schedule impact"),
                    label(order_of(env, arguments), "priority_impact"),
                    env._("Checked again"),
                )
            ],
        )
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
    summary=lambda env, arguments: (
        order_checks.may_request_review(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Priority review"),
                    label(order_of(env, arguments), "priority_review_status"),
                    env._("Waiting"),
                )
            ],
        )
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
    summary=lambda env, arguments: (
        order_checks.may_check_priority(env, order_of(env, arguments))
        or priority_summary(env, arguments, selection_label(order_of(env, arguments), "priority_request", "accepted"))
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
    summary=lambda env, arguments: (
        order_checks.may_decline_priority(env, order_of(env, arguments))
        or priority_summary(env, arguments, selection_label(order_of(env, arguments), "priority_request", "declined"))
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
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.may_offer_earliest_date(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [
                change(
                    env._("Requested date"),
                    spoken_day(env, order_of(env, arguments).requested_date),
                    spoken_day(env, order_of(env, arguments).priority_earliest_date),
                )
            ],
        )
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
    TIER_CONFIRM,
    summary=lambda env, arguments: (
        order_checks.may_check_feasibility(env, order_of(env, arguments))
        or fields_summary(
            order_of(env, arguments),
            [change(env._("Can be performed"), label(order_of(env, arguments), "can_perform"), env._("Checked again"))],
        )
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
