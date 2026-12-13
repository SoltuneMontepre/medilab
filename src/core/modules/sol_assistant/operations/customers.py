"""The assistant's changes to customers, made as the customer form makes them. Nothing about a customer is filled in
that the person did not give."""

from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODULE_COMMERCE
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations import order_checks
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, warning
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER

_lt = LazyTranslate(__name__)

# The customer form's fields the assistant fills, by argument.
CUSTOMER_FIELDS = {
    "name": "name",
    "tax_code": "vat",
    "street": "street",
    "city": "city",
    "phone": "phone",
    "email": "email",
}
DETAILS = {
    "name": {"type": "string", "description": "The company's or the person's name"},
    "tax_code": {"type": "string", "description": "The tax code (mã số thuế), only as the person gave it"},
    "street": {"type": "string"},
    "city": {"type": "string"},
    "phone": {"type": "string"},
    "email": {"type": "string"},
}
NOT_GUESSED = " Ask the person for any detail they did not give; never fill in a tax code, address or contact."

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_CUSTOMER, name)
        for name in ("code", "name", "vat", "street", "city", "phone", "email", "_has_permission")
    ),
]


def may_add(env):
    return installed(MODULE_COMMERCE)(env) and env[MODEL_CUSTOMER]._has_permission("create")


def may_change(env):
    return installed(MODULE_COMMERCE)(env) and env[MODEL_CUSTOMER]._has_permission("edit")


def values_of(env, arguments):
    """The customer's values the arguments give, trimmed; an empty name is refused."""
    values = {name: (arguments[key] or "").strip() for key, name in CUSTOMER_FIELDS.items() if key in arguments}
    if "name" in values and not values["name"]:
        raise OperationRefused(env._("Ask the person for the customer's name."))
    return values


def field_label(env, name):
    return env[MODEL_CUSTOMER]._fields[name].get_description(env)["string"]


def same_tax_code(env, customer, values):
    """A warning naming another customer the person may read with the same tax code."""
    if not values.get("vat"):
        return []
    other = env[MODEL_CUSTOMER].search(Domain("vat", "=", values["vat"]) & Domain("id", "!=", customer.id), limit=1)
    if not other:
        return []
    return [
        warning(
            env._("%(customer)s already has the tax code %(code)s.", customer=other.display_name, code=values["vat"])
        )
    ]


def customer_row(customer):
    return {
        "id": customer.id,
        "code": customer.code,
        "name": customer.name,
        "tax_code": customer.vat or "",
        "street": customer.street or "",
        "city": customer.city or "",
        "phone": customer.phone or "",
        "email": customer.email or "",
    }


def the_customer(env, arguments, data):
    return [env[MODEL_CUSTOMER].browse(data["id"])]


def create_summary(env, arguments):
    env[MODEL_CUSTOMER].check_access("create")
    values = values_of(env, arguments)
    customer = env[MODEL_CUSTOMER]
    return fields_summary(
        customer,
        [change(field_label(env, name), "", value) for name, value in values.items()],
        warnings=same_tax_code(env, customer, values),
    )


@assistant_operation(
    "customer.create",
    "Add a customer, as Sales adds one on the customer form, with the details the person gave: its name, and its tax "
    "code, address, phone and e-mail when given. Look it up with record.find first, so a customer is not added "
    "twice." + NOT_GUESSED,
    {
        "type": "object",
        "properties": DETAILS,
        "required": ["name"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=create_summary,
    category="priority-orders",
    label=_lt("Adding a customer"),
    done_label=_lt("Added a customer"),
    available=may_add,
    records=the_customer,
    confirmation=lambda env, arguments, data: env._(
        "Customer %(customer)s was added as %(code)s.", customer=data["name"], code=data["code"]
    ),
)
def create_customer(env, arguments):
    return customer_row(env[MODEL_CUSTOMER].create(values_of(env, arguments)))


def update_summary(env, arguments):
    customer = find_readable(env, MODEL_CUSTOMER, arguments["customer_id"])
    values = values_of(env, arguments)
    if not values:
        raise OperationRefused(env._("Nothing to change was given."))
    order_checks.rehearse(env, lambda: customer.write(values))
    return fields_summary(
        customer,
        [
            change(field_label(env, name), customer[name], value)
            for name, value in values.items()
            if (customer[name] or "") != value
        ],
        warnings=same_tax_code(env, customer, values),
    )


@assistant_operation(
    "customer.update",
    "Change a customer's name, tax code, address, phone or e-mail, as the customer form changes them. Find the "
    "customer with record.find first." + NOT_GUESSED,
    {
        "type": "object",
        "properties": {
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            **DETAILS,
        },
        "required": ["customer_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=update_summary,
    category="priority-orders",
    label=_lt("Changing a customer"),
    done_label=_lt("Changed a customer"),
    available=may_change,
    records=the_customer,
    confirmation=lambda env, arguments, data: env._("Customer %s was changed.", data["name"]),
)
def update_customer(env, arguments):
    customer = find_readable(env, MODEL_CUSTOMER, arguments["customer_id"])
    customer.write(values_of(env, arguments))
    return customer_row(customer)
