"""The accountant recording cash or a bank transfer directly, as the payment form does: the payment is created for a
payment request or the final invoice of a customer on credit, then confirmed with the form's Confirm button. The
payment is confirmed at once, so it is one change the person confirms first."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import (
    MODEL_INVOICE,
    MODEL_PAYMENT,
    MODEL_PAYMENT_REQUEST,
    RECORDED_METHODS,
)
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.order_checks import rehearse
from odoo.addons.sol_assistant.operations.orders import money
from odoo.addons.sol_assistant.operations.payments import (
    amount_of,
    payment_detail,
    received_at_of,
    reviews_payments,
)
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_PAYMENT, "method"),
    (MODEL_PAYMENT, "received_at"),
    (MODEL_PAYMENT, "memo"),
    (MODEL_PAYMENT, "state"),
    (MODEL_PAYMENT, "_payment_values"),
    (MODEL_PAYMENT, "_receipt_time"),
    (MODEL_PAYMENT, "_check_billing"),
    (MODEL_PAYMENT, "action_post"),
    (MODEL_INVOICE, "invoice_kind"),
    (MODEL_INVOICE, "amount_residual"),
]


def target_of(env, arguments):
    """The payment request, or the posted final invoice still owed, the payment is for."""
    if bool(arguments.get("payment_request_id")) == bool(arguments.get("invoice_id")):
        raise OperationRefused(env._("Name either the payment request or the final invoice the payment is for."))
    if arguments.get("payment_request_id"):
        return find_readable(env, MODEL_PAYMENT_REQUEST, arguments["payment_request_id"])
    invoice = find_readable(env, MODEL_INVOICE, arguments["invoice_id"])
    if invoice.state != "posted" or invoice.invoice_kind != "final" or not invoice.amount_residual:
        raise OperationRefused(env._("A payment is recorded directly only on a posted final invoice still owed."))
    return invoice


def payment_values(env, arguments, target):
    """What the payment form holds once the person chose what the payment is for, the method, the amount and when
    it was received, as the form fills the rest in."""
    payments = env[MODEL_PAYMENT]
    values = payments._payment_values(target, amount_of(env, arguments, target), arguments["method"])
    values["received_at"] = payments._receipt_time(received_at_of(env, arguments["received_at"]))
    if arguments.get("reference"):
        values["memo"] = arguments["reference"]
    return values


def record(env, arguments):
    """Create the payment as the form saves it, then confirm it as its Confirm button does."""
    env[MODEL_PAYMENT]._check_billing()
    payment = env[MODEL_PAYMENT].create(payment_values(env, arguments, target_of(env, arguments)))
    payment.action_post()
    return payment


def record_summary(env, arguments):
    target = target_of(env, arguments)
    # The payment is created and confirmed, then undone, so every refusal of the form's Confirm button is raised.
    rehearse(env, lambda: record(env, arguments))
    return fields_summary(
        target,
        [
            change(env._("Amount"), "", money(target, amount_of(env, arguments, target))),
            change(env._("Method"), "", selection_label(env[MODEL_PAYMENT], "method", arguments["method"])),
            change(env._("Received"), "", arguments["received_at"]),
            arguments.get("reference") and change(env._("Reference"), "", arguments["reference"]),
            change(env._("Status"), "", selection_label(env[MODEL_PAYMENT], "state", "paid")),
        ],
    )


@assistant_operation(
    "payment.create",
    "Record cash or a bank transfer the accountant received, against a payment request or the posted final invoice of "
    "a customer on credit, as the payment form does, and confirm it at once: it is applied and the customer receives "
    "the receipt. Ask for the amount, the method and when it was received; never assume them.",
    {
        "type": "object",
        "properties": {
            "payment_request_id": {"type": "integer"},
            "invoice_id": {"type": "integer"},
            "amount": {
                "type": "number",
                "description": "The amount received, in the request's or invoice's currency, as a plain number without "
                "a separator between thousands: 324.775 ₫ is 324775",
            },
            "method": {"type": "string", "enum": list(RECORDED_METHODS)},
            "received_at": {"type": "string", "description": "YYYY-MM-DD HH:MM"},
            "reference": {"type": "string", "description": "The bank or cash reference"},
        },
        "required": ["amount", "method", "received_at"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=record_summary,
    category="quotations-invoices",
    label=_lt("Recording a payment"),
    done_label=_lt("Recorded a payment"),
    available=reviews_payments,
    records=lambda env, arguments, data: [env[MODEL_PAYMENT].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "The payment of %(payment)s is %(status)s.", payment=data["name"], status=data["status"]
    ),
)
def create_payment(env, arguments):
    return payment_detail(record(env, arguments))
