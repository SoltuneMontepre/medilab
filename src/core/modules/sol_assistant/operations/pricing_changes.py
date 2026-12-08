"""The assistant's changes to E-commerce's prices and taxes: a parameter's price and its periods, a tax's rates, and
service packages that follow a regulation, by the same create, write and archive as their forms. Only while
E-commerce is installed. A price, a rate or a package is never deleted."""

from odoo.addons.sol_assistant.services.master_data_edits import DAY, NUMBER, RECORD, TEXT, WHOLE, Editable, declare
from odoo.addons.sol_assistant.services.read_specs import COMMERCE, QUOTATIONS_INVOICES

EDITABLES = (
    Editable(
        "parameter_price",
        "medilab.parameter.price",
        "the price of a test parameter with its tax; writing the price today sets it from today, as the list does",
        {"parameter_id": RECORD, "list_price": NUMBER, "tax_id": RECORD},
        required=("parameter_id", "tax_id"),
        ends=("parameter_id",),
        archive=True,
        module=COMMERCE,
        category=QUOTATIONS_INVOICES,
    ),
    Editable(
        "price_period",
        "medilab.price.period",
        "a period a parameter's price is in force, from a first day to an optional last day; periods of one price "
        "may not overlap",
        {"parameter_price_id": RECORD, "list_price": NUMBER, "valid_from": DAY, "valid_until": DAY},
        required=("parameter_price_id", "list_price", "valid_from"),
        ends=("parameter_price_id",),
        module=COMMERCE,
        category=QUOTATIONS_INVOICES,
    ),
    Editable(
        "tax_rate",
        "medilab.tax.rate",
        "the rate of a tax, such as VAT, in percent from a first day to an optional last day",
        {"tax_id": RECORD, "rate": NUMBER, "valid_from": DAY, "valid_until": DAY},
        required=("tax_id", "rate", "valid_from"),
        ends=("tax_id",),
        module=COMMERCE,
        category=QUOTATIONS_INVOICES,
    ),
    Editable(
        "service_package",
        "medilab.service.package",
        "a service package that follows a regulation, holding only parameters the regulation limits, with its tax",
        {"code": TEXT, "name": TEXT, "regulation_id": RECORD, "tax_id": RECORD},
        required=("code", "name", "regulation_id", "tax_id"),
        archive=True,
        module=COMMERCE,
        category=QUOTATIONS_INVOICES,
    ),
    Editable(
        "service_package_line",
        "medilab.service.package.line",
        "a parameter of a service package with how many tests of it the package holds",
        {"package_id": RECORD, "parameter_id": RECORD, "quantity": WHOLE},
        required=("package_id", "parameter_id"),
        ends=("package_id", "parameter_id"),
        module=COMMERCE,
        category=QUOTATIONS_INVOICES,
    ),
)

for editable_kind in EDITABLES:
    declare(editable_kind)
