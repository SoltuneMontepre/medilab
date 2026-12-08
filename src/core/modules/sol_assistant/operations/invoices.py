"""The assistant's reads and changes of customers' invoices: the accountant's invoice list, what an order still owes,
and the buttons of the order and invoice forms that create the final invoice, post it, e-mail it and adjust it. Every
change of an invoice is confirmed by the person first."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.fields import Command, Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import BILLING_GROUPS, MODEL_INVOICE, MODEL_ORDER, PERIODS
from odoo.addons.sol_assistant.constants.finance import (
    ADJUSTED_KINDS,
    INVOICE_KINDS,
    INVOICE_LISTS,
    MODEL_INVOICE_ADJUSTMENT,
    MODEL_INVOICE_WIZARD,
    PAID_STATES,
)
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ
from odoo.addons.sol_assistant.operations.order_checks import rehearse
from odoo.addons.sol_assistant.operations.orders import (
    customer_partner,
    day,
    label,
    money,
    order_of,
    payment_row,
)
from odoo.addons.sol_assistant.operations.payments import invoice_row, works_with_payments
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import (
    LINE_ADDED,
    change,
    fields_summary,
    line,
    selection_label,
    warning,
)

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_INVOICE, "invoice_kind"),
    (MODEL_INVOICE, "state"),
    (MODEL_INVOICE, "payment_state"),
    (MODEL_INVOICE, "amount_residual"),
    (MODEL_INVOICE, "amount_owed"),
    (MODEL_INVOICE, "is_overdue"),
    (MODEL_INVOICE, "invoice_date"),
    (MODEL_INVOICE, "invoice_date_due"),
    (MODEL_INVOICE, "order_id"),
    (MODEL_INVOICE, "adjusted_invoice_id"),
    (MODEL_INVOICE, "sent_at"),
    (MODEL_INVOICE, "is_move_sent"),
    (MODEL_INVOICE, "partner_id.email_bounced"),
    (MODEL_INVOICE, "_check_billing"),
    (MODEL_INVOICE, "action_post"),
    (MODEL_INVOICE, "action_send_invoice"),
    (MODEL_ORDER, "can_invoice_credit_order"),
    (MODEL_ORDER, "invoice_status"),
    (MODEL_ORDER, "invoice_ids"),
    (MODEL_ORDER, "pending_amount"),
    (MODEL_ORDER, "payment_status"),
    (MODEL_INVOICE_WIZARD, "advance_payment_method"),
    (MODEL_INVOICE_WIZARD, "sale_order_ids"),
    (MODEL_INVOICE_WIZARD, "create_invoices"),
    (MODEL_INVOICE_ADJUSTMENT, "move_id"),
    (MODEL_INVOICE_ADJUSTMENT, "difference"),
    (MODEL_INVOICE_ADJUSTMENT, "action_adjust"),
]

INVOICE_ARGUMENTS = {
    "type": "object",
    "properties": {"invoice_id": {"type": "integer"}},
    "required": ["invoice_id"],
    "additionalProperties": False,
}
POSTED = Domain("state", "=", "posted")
OVERDUE = Domain("is_overdue", "=", True)
LISTS = {
    "draft": Domain("state", "=", "draft"),
    "not_paid": POSTED & Domain("payment_state", "=", "not_paid"),
    "partial": POSTED & Domain("payment_state", "=", "partial"),
    "paid": POSTED & Domain("payment_state", "in", list(PAID_STATES)),
    "owed": POSTED & Domain("amount_residual", ">", 0),
    "overdue": OVERDUE,
}


def bills(env):
    """Whether the person posts, e-mails and adjusts invoices, as the invoice form's buttons allow."""
    return works_with_payments(env) and any(env.user.has_group(group) for group in BILLING_GROUPS)


def invoice_of(env, arguments):
    invoice = find_readable(env, MODEL_INVOICE, arguments["invoice_id"])
    if not invoice.invoice_kind:
        raise OperationRefused(env._("%s is not an invoice of an order.", invoice.display_name))
    return invoice


def invoice_lines(invoice):
    """An invoice's billed lines, each as a line of a change's summary."""
    return [
        line(
            LINE_ADDED,
            item.name or item.product_id.display_name,
            [
                change(invoice.env._("Quantity"), "", str(item.quantity)),
                change(invoice.env._("Amount"), "", money(invoice, item.price_subtotal)),
            ],
        )
        for item in invoice.invoice_line_ids
        if item.display_type == "product"
    ]


def invoice_detail(invoice):
    """An invoice as its form shows it: dates, lines, totals, what it adjusts and when it went to the customer."""
    return {
        **invoice_row(invoice),
        "date": invoice.invoice_date,
        "lines": [
            {
                "item": item.name or item.product_id.display_name,
                "quantity": item.quantity,
                "amount": money(invoice, item.price_subtotal),
            }
            for item in invoice.invoice_line_ids
            if item.display_type == "product"
        ],
        "untaxed_total": money(invoice, invoice.amount_untaxed),
        "tax": money(invoice, invoice.amount_tax),
        "adjusts": (invoice.adjusted_invoice_id or invoice.reversed_entry_id).name or "",
        "sent": day(invoice, invoice.sent_at),
    }


@assistant_operation(
    "invoice.list",
    "List customers' invoices: drafts to post, posted ones not paid, partly paid or paid, all still owed, or overdue; "
    "optionally of one kind, of one customer (find it with record.find first) and dated in a period or between two "
    "dates. Overdue invoices come first. Returns at most 50 invoices with what each still owes and the count of all.",
    {
        "type": "object",
        "properties": {
            "list": {"type": "string", "enum": list(INVOICE_LISTS)},
            "kind": {"type": "string", "enum": list(INVOICE_KINDS)},
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            "period": {"type": "string", "enum": list(PERIODS)},
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD, included"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many invoices to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading invoices"),
    done_label=_lt("Read invoices"),
    available=works_with_payments,
    records=lambda env, arguments, data: [listed(env, MODEL_INVOICE, data["invoices"])],
)
def list_invoices(env, arguments):
    invoices = env[MODEL_INVOICE]
    domain = Domain("invoice_kind", "!=", False) & dated(env, arguments)
    if arguments.get("list"):
        domain &= LISTS[arguments["list"]]
    if arguments.get("kind"):
        domain &= Domain("invoice_kind", "=", arguments["kind"])
    if arguments.get("customer_id"):
        partner = customer_partner(env, arguments["customer_id"])
        domain &= Domain("partner_id", "child_of", partner.commercial_partner_id.id)
    offset = arguments.get("offset", 0)
    # Overdue invoices come first, the longest overdue first, then the others, the newest first.
    overdue = invoices.search(domain & OVERDUE, order="invoice_date_due, id")
    found = overdue[offset : offset + LIST_LIMIT]
    if len(found) < LIST_LIMIT:
        found |= invoices.search(
            domain & ~OVERDUE,
            order="invoice_date desc, id desc",
            offset=max(offset - len(overdue), 0),
            limit=LIST_LIMIT - len(found),
        )
    return {"count": invoices.search_count(domain), "invoices": [invoice_row(invoice) for invoice in found]}


def dated(env, arguments):
    """The invoices whose invoice date, a day, is in the period or between the dates, in the person's day."""
    today = datetime.now(ZoneInfo(env.user.tz or env.company.tz or "UTC")).date()
    domain = Domain.TRUE
    if arguments.get("period"):
        first = {
            "today": today,
            "this_week": today - timedelta(days=today.weekday()),
            "this_month": today.replace(day=1),
        }[arguments["period"]]
        domain &= Domain("invoice_date", ">=", first)
    try:
        if arguments.get("date_from"):
            domain &= Domain("invoice_date", ">=", fields.Date.to_date(arguments["date_from"]))
        if arguments.get("date_to"):
            domain &= Domain("invoice_date", "<=", fields.Date.to_date(arguments["date_to"]))
    except ValueError as error:
        raise OperationRefused(env._("A date must be written as YYYY-MM-DD.")) from error
    return domain


@assistant_operation(
    "invoice.owed",
    "What an order still owes: its payment request with what is confirmed, waits for the accountant and is still "
    "needed, payments waiting for confirmation, and each invoice with what it still owes.",
    {
        "type": "object",
        "properties": {"order_id": {"type": "integer"}},
        "required": ["order_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading what is owed"),
    done_label=_lt("Read what is owed"),
    available=works_with_payments,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse(arguments["order_id"])],
)
def owed_on_order(env, arguments):
    order = order_of(env, arguments)
    invoices = env[MODEL_INVOICE].search(
        Domain("order_id", "=", order.id) & Domain("invoice_kind", "!=", False), order="invoice_date, id"
    )
    posted = invoices.filtered(lambda invoice: invoice.state == "posted" and invoice.invoice_kind in ADJUSTED_KINDS)
    return {
        "order": order.name,
        "customer": order.customer_id.display_name or order.partner_id.display_name or "",
        "total": money(order, order.amount_total),
        "payment_status": label(order, "payment_status"),
        "payment_request": payment_row(order),
        "waiting_for_confirmation": money(order, order.pending_amount),
        "owed_on_posted_invoices": money(order, sum(posted.mapped("amount_owed"))),
        "invoices": [invoice_row(invoice) for invoice in invoices],
    }


def final_invoice_dialog(env, order):
    """Odoo's Create invoices dialog of the order, with the method the order form's button opens it with."""
    return (
        env[MODEL_INVOICE_WIZARD]
        .with_context(active_model=MODEL_ORDER, active_ids=order.ids, active_id=order.id)
        .create({"advance_payment_method": "delivered", "sale_order_ids": [Command.set(order.ids)]})
    )


def drafted(order, before):
    """The final invoice the dialog drafted, among the order's invoices; the order reads them with full rights."""
    return (order.sudo().invoice_ids - before).filtered(lambda invoice: invoice.invoice_kind == "final")[-1:]


def invoiceable(env, arguments):
    """The order whose final invoice the person creates, refused as the order form hides or refuses its button."""
    order = order_of(env, arguments)
    if not order.can_invoice_credit_order or order.invoice_status != "to invoice":
        raise OperationRefused(
            env._("Order %s has no final invoice to create: it is not on credit with testing completed.", order.name)
        )
    return order


def final_summary(env, arguments):
    """The final invoice the dialog would draft, worked out by drafting it and undoing it, with its lines."""
    order = invoiceable(env, arguments)
    shown = {}

    def steps():
        before = order.sudo().invoice_ids
        final_invoice_dialog(env, order).create_invoices()
        # The dialog drafts the invoice with full rights; it is read the same way only to show its lines.
        invoice = drafted(order, before)
        shown["lines"] = invoice_lines(invoice)
        shown["total"] = money(invoice, invoice.amount_total)

    rehearse(env, steps)
    return fields_summary(
        order,
        [
            change(env._("Invoice"), "", selection_label(env[MODEL_INVOICE], "invoice_kind", "final")),
            change(env._("Status"), "", selection_label(env[MODEL_INVOICE], "state", "draft")),
            change(env._("Total"), "", shown.get("total")),
        ],
        lines=shown.get("lines", ()),
    )


@assistant_operation(
    "invoice.create_final",
    "Create the final invoice of a confirmed order of a customer on credit once its testing is completed, as the "
    "order's Create invoice dialog does. The invoice stays a draft until the accountant posts it.",
    {
        "type": "object",
        "properties": {"order_id": {"type": "integer"}},
        "required": ["order_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=final_summary,
    category="quotations-invoices",
    label=_lt("Creating the final invoice"),
    done_label=_lt("Created the final invoice"),
    available=works_with_payments,
    records=lambda env, arguments, data: [env[MODEL_ORDER].browse(arguments["order_id"])],
    confirmation=lambda env, arguments, data: env._(
        "The final invoice of order %(order)s is drafted for %(total)s and waits for the accountant to post it.",
        order=data["order"],
        total=data["total"],
    ),
)
def create_final_invoice(env, arguments):
    order = invoiceable(env, arguments)
    before = order.sudo().invoice_ids
    final_invoice_dialog(env, order).create_invoices()
    invoice = drafted(order, before)
    readable = env[MODEL_INVOICE].search([("id", "=", invoice.id)])
    return {
        "order": order.name,
        "total": money(invoice, invoice.amount_total),
        "invoice": invoice_detail(readable) if readable else None,
    }


def postable(env, arguments):
    """The draft invoice the accountant posts, refused as the invoice form's Confirm button refuses it."""
    invoice = invoice_of(env, arguments)
    invoice._check_billing()
    if invoice.state != "draft":
        raise OperationRefused(env._("Only a draft invoice is posted."))
    return invoice


def post_summary(env, arguments):
    invoice = postable(env, arguments)
    return fields_summary(
        invoice,
        [
            change(env._("Status"), label(invoice, "state"), selection_label(invoice, "state", "posted")),
            change(env._("Total"), "", money(invoice, invoice.amount_total)),
        ],
        lines=invoice_lines(invoice),
    )


def done(env, arguments):
    """The invoice a change was made on, read back as the person, for its confirmation."""
    invoice = env[MODEL_INVOICE].browse(arguments["invoice_id"])
    return {
        "invoice": invoice.name or "",
        "customer": invoice.partner_id.display_name or "",
        "total": money(invoice, invoice.amount_total),
        "owed": money(invoice, invoice.amount_owed),
    }


@assistant_operation(
    "invoice.post",
    "Post a draft invoice, as the invoice form's Confirm button does: it gets its number, the customer sees it on the "
    "portal and the posting task waiting in the accountants' queue is done.",
    INVOICE_ARGUMENTS,
    TIER_CONFIRM,
    summary=post_summary,
    category="quotations-invoices",
    label=_lt("Posting an invoice"),
    done_label=_lt("Posted an invoice"),
    available=bills,
    records=lambda env, arguments, data: [env[MODEL_INVOICE].browse(arguments["invoice_id"])],
    confirmation=lambda env, arguments, data: env._(
        "Invoice %(invoice)s of %(total)s for %(customer)s is posted.", **done(env, arguments)
    ),
)
def post_invoice(env, arguments):
    invoice = invoice_of(env, arguments)
    invoice.action_post()
    return invoice_detail(invoice)


def sendable(env, arguments):
    """The posted invoice the accountant e-mails, refused as the invoice form's Send button refuses it. An invoice is
    e-mailed once: the button sends nothing more the second time."""
    invoice = invoice_of(env, arguments)
    invoice._check_billing()
    if invoice.state != "posted":
        raise OperationRefused(env._("Only a posted invoice can be e-mailed."))
    if invoice.is_move_sent:
        raise OperationRefused(env._("Invoice %s was already e-mailed to the customer.", invoice.name))
    return invoice


def send_summary(env, arguments):
    invoice = sendable(env, arguments)
    partner = invoice.partner_id
    warnings = []
    if not partner.email:
        warnings.append(warning(env._("%s has no e-mail address.", partner.display_name)))
    elif partner.email_bounced:
        warnings.append(warning(env._("E-mails to %s bounced; the address waits for the customer.", partner.email)))
    return fields_summary(
        invoice,
        [
            change(env._("E-mail to"), "", partner.email or partner.display_name),
            change(env._("Attachment"), "", f"{invoice.name}.pdf"),
        ],
        warnings=warnings,
    )


@assistant_operation(
    "invoice.send",
    "E-mail a posted invoice to the customer with its PDF attached, as the invoice form's Send button does.",
    INVOICE_ARGUMENTS,
    TIER_CONFIRM,
    summary=send_summary,
    category="quotations-invoices",
    label=_lt("E-mailing an invoice"),
    done_label=_lt("E-mailed an invoice"),
    available=bills,
    records=lambda env, arguments, data: [env[MODEL_INVOICE].browse(arguments["invoice_id"])],
    confirmation=lambda env, arguments, data: env._(
        "Invoice %(invoice)s was e-mailed to %(customer)s.", **done(env, arguments)
    ),
)
def send_invoice(env, arguments):
    invoice = invoice_of(env, arguments)
    invoice.action_send_invoice()
    return invoice_detail(invoice)


def difference_of(env, arguments):
    try:
        difference = float(arguments["difference"])
    except (TypeError, ValueError) as error:
        raise OperationRefused(env._("Give the difference as a number: below zero lowers the invoice.")) from error
    if not difference:
        raise OperationRefused(env._("An adjustment needs a difference."))
    return difference


def adjustable(env, arguments):
    """The posted invoice the accountant adjusts, refused as the invoice form's Adjust button refuses it."""
    invoice = invoice_of(env, arguments)
    invoice._check_billing()
    env[MODEL_INVOICE_ADJUSTMENT].check_access("create")
    if invoice.state != "posted" or invoice.move_type != "out_invoice" or invoice.invoice_kind not in ADJUSTED_KINDS:
        raise OperationRefused(env._("Only a posted advance or final invoice can be adjusted."))
    return invoice


def adjust_summary(env, arguments):
    invoice = adjustable(env, arguments)
    difference = difference_of(env, arguments)
    return fields_summary(
        invoice,
        [
            change(env._("Adjustment"), "", money(invoice, difference)),
            change(
                env._("Still owed"),
                money(invoice, invoice.amount_owed),
                money(invoice, invoice.amount_owed + difference),
            ),
        ],
        warnings=[warning(env._("The adjustment invoice is posted at once; the invoice it corrects is unchanged."))],
    )


def adjusted(env, arguments, data):
    invoice = done(env, arguments)
    return env._(
        "Adjustment invoice %(adjustment)s is posted; invoice %(invoice)s now owes %(owed)s.",
        adjustment=data["adjustment"]["name"],
        invoice=invoice["invoice"],
        owed=invoice["owed"],
    )


@assistant_operation(
    "invoice.adjust",
    "Correct a posted advance or final invoice with an adjustment invoice of the signed difference, as the invoice "
    "form's Adjust dialog does: below zero lowers what is owed, above zero raises it. A posted invoice is never "
    "edited. Ask for the difference; never work one out.",
    {
        "type": "object",
        "properties": {
            "invoice_id": {"type": "integer"},
            "difference": {"type": "number", "description": "Signed, in the invoice's currency; below zero lowers"},
        },
        "required": ["invoice_id", "difference"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=adjust_summary,
    category="quotations-invoices",
    label=_lt("Adjusting an invoice"),
    done_label=_lt("Adjusted an invoice"),
    available=bills,
    records=lambda env, arguments, data: [
        env[MODEL_INVOICE].browse(arguments["invoice_id"]),
        env[MODEL_INVOICE].browse(data["adjustment"]["id"]),
    ],
    confirmation=adjusted,
)
def adjust_invoice(env, arguments):
    invoice = adjustable(env, arguments)
    dialog = env[MODEL_INVOICE_ADJUSTMENT].create({"move_id": invoice.id, "difference": difference_of(env, arguments)})
    action = dialog.action_adjust()
    adjustment = env[MODEL_INVOICE].browse(action["res_id"])
    return {**invoice_detail(invoice), "adjustment": invoice_row(adjustment)}
