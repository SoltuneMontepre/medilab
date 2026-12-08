"""The accountant's overview read by the assistant: what waits, the month's money, what customers owe by age and the
latest payments, as the accounting overview shows them to the person."""

from odoo.tools.misc import format_amount
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.finance import MODEL_ACCOUNTING_OVERVIEW
from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.operations.payments import works_with_payments
from odoo.addons.sol_assistant.services.operations import assistant_operation

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [(MODEL_ACCOUNTING_OVERVIEW, "get_overview_data")]


@assistant_operation(
    "accounting.overview",
    "The accountant's overview: what waits (payments to confirm, draft invoices to post, days to reconcile, overdue "
    "invoices), the month's money, what customers owe by how long it is overdue and the latest payments, each as far "
    "as the person may open it.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    category="quotations-invoices",
    label=_lt("Reading the accounting overview"),
    done_label=_lt("Read the accounting overview"),
    available=works_with_payments,
)
def accounting_overview(env, arguments):
    data = env[MODEL_ACCOUNTING_OVERVIEW].get_overview_data()
    currency = env.company.currency_id

    def amount(value):
        return format_amount(env, value, currency) if value is not None else None

    return {
        "sections": [
            {
                "section": section["label"],
                "figures": [
                    {"figure": tile["label"], "count": tile["count"], "amount": amount(tile["amount"])}
                    for tile in section["tiles"]
                ],
            }
            for section in data["sections"].values()
        ],
        "latest_payments": [
            {
                "date": payment["date"],
                "customer": payment["customer"],
                "method": payment["method"],
                "amount": amount(payment["amount"]),
                "status": payment["status"],
            }
            for payment in data["payments"]
        ],
    }
