"""The assistant's reads and uses of a customer's order templates, made by the methods the template form's Create order
button and the order form's Save as template button call."""

from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import (
    MODEL_ORDER,
    MODEL_ORDER_TEMPLATE,
    MODEL_ORDER_TEMPLATE_SAVE,
    MODULE_COMMERCE,
)
from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ, TIER_WRITE
from odoo.addons.sol_assistant.operations import order_checks
from odoo.addons.sol_assistant.operations.orders import money, order_detail
from odoo.addons.sol_assistant.services.operations import (
    OperationRefused,
    assistant_operation,
    find_readable,
    installed,
)
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import LINE_ADDED, change, fields_summary, line, warning
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    *(
        (MODEL_ORDER_TEMPLATE, name)
        for name in (
            "_has_permission",
            "customer_id",
            "line_ids.product_id",
            "line_ids.quantity",
            "line_ids._unavailability_reason",
            "source_customer_matches",
            "source_order_id",
            "_check_source",
            "action_create_order",
        )
    ),
    *((MODEL_ORDER_TEMPLATE_SAVE, name) for name in ("order_id", "action_save")),
    *(
        (MODEL_ORDER, name)
        for name in (
            "customer_id",
            "amount_total",
            "action_save_as_template",
            "_catalog_lines",
            "order_line.product_uom_qty",
        )
    ),
]


def works_with_templates(env):
    return installed(MODULE_COMMERCE)(env) and env[MODEL_ORDER_TEMPLATE]._has_permission("read")


def template_of(env, arguments):
    return find_readable(env, MODEL_ORDER_TEMPLATE, arguments["template_id"])


def template_row(template):
    """A template as its list and form show it: its customer, its selections and what of them cannot be ordered now."""
    return {
        "id": template.id,
        "name": template.name,
        "customer": template.customer_id.name or "",
        "selections": [{"item": item.product_id.display_name, "quantity": item.quantity} for item in template.line_ids],
        "left_out_now": [
            {"item": item.product_id.display_name, "reason": reason}
            for item in template.line_ids
            if (reason := item._unavailability_reason())
        ],
        "usable": template.active and template.source_customer_matches,
    }


@assistant_operation(
    "order_template.list",
    "List the order templates the person may use, of one customer (find it with record.find first) or by name, with "
    "their selections and what of them cannot be ordered now. Returns at most 50 with the count of all.",
    {
        "type": "object",
        "properties": {
            "customer_id": {"type": "integer", "description": "The customer's id, from record.find of a customer"},
            "text": {"type": "string", "description": "Part of the template's name"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading order templates"),
    done_label=_lt("Read order templates"),
    available=works_with_templates,
    records=lambda env, arguments, data: [listed(env, MODEL_ORDER_TEMPLATE, data["templates"])],
)
def list_templates(env, arguments):
    templates = env[MODEL_ORDER_TEMPLATE]
    domain = Domain.TRUE
    if arguments.get("customer_id"):
        domain &= Domain("customer_id", "=", find_readable(env, MODEL_CUSTOMER, arguments["customer_id"]).id)
    if arguments.get("text"):
        domain &= Domain("name", "ilike", arguments["text"])
    found = templates.search(domain, limit=LIST_LIMIT)
    return {"count": templates.search_count(domain), "templates": [template_row(item) for item in found]}


def may_use(env, template):
    """What the Create order button refuses before it creates the order."""
    env[MODEL_ORDER].check_access("create")
    template._check_source(template.source_order_id)
    if not template.source_customer_matches:
        raise ValidationError(env._("The source order no longer belongs to the saved customer."))
    if not template.active or not template.customer_id.sudo().active:
        raise ValidationError(env._("An archived template or customer cannot be used to create an order."))
    if all(item._unavailability_reason() for item in template.line_ids):
        raise OperationRefused(env._("None of the selections of template %s can be ordered now.", template.name))


def from_template_summary(env, arguments):
    template = template_of(env, arguments)
    may_use(env, template)
    # Why each selection cannot be ordered now, empty for one that can.
    reasons = [(item, item._unavailability_reason()) for item in template.line_ids]
    return fields_summary(
        env[MODEL_ORDER],
        [
            change(env._("Customer"), "", template.customer_id.name),
            change(env._("Order template"), "", template.name),
        ],
        lines=[
            line(LINE_ADDED, item.product_id.display_name, [change(env._("Quantity"), "", str(item.quantity))])
            for item, reason in reasons
            if not reason
        ],
        warnings=[
            warning(env._("%(item)s is left out: %(reason)s", item=item.product_id.display_name, reason=reason))
            for item, reason in reasons
            if reason
        ],
    )


def created(env, data):
    return env[MODEL_ORDER].browse(data["id"])


@assistant_operation(
    "order.from_template",
    "Create a draft order from one of a customer's order templates, found with order_template.list, as the template's "
    "Create order button does: its selections that can still be ordered are added, the others left out. A line that "
    "can be ordered on only one sample type gets it; any other line's sample type is then set with order.update.",
    {
        "type": "object",
        "properties": {
            "template_id": {"type": "integer", "description": "The template's id, from order_template.list"}
        },
        "required": ["template_id"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    summary=from_template_summary,
    category="priority-orders",
    label=_lt("Creating an order from a template"),
    done_label=_lt("Created an order from a template"),
    available=works_with_templates,
    records=lambda env, arguments, data: [created(env, data)],
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s was created for %(customer)s from template %(template)s, %(total)s.",
        order=created(env, data).name,
        customer=created(env, data).customer_id.name,
        template=template_of(env, arguments).name,
        total=money(created(env, data), created(env, data).amount_total),
    ),
)
def order_from_template(env, arguments):
    action = template_of(env, arguments).action_create_order()
    return order_detail(env[MODEL_ORDER].browse(action["res_id"]))


def name_of(env, arguments):
    name = (arguments["name"] or "").strip()
    if not name:
        raise OperationRefused(env._("Ask the person what to name the template."))
    return name


def save(env, order, name):
    """Save the order's selections as the Save as template button and its dialog do."""
    order.action_save_as_template()
    action = env[MODEL_ORDER_TEMPLATE_SAVE].create({"order_id": order.id, "name": name}).action_save()
    return env[MODEL_ORDER_TEMPLATE].browse(action["res_id"])


def save_summary(env, arguments):
    order = find_readable(env, MODEL_ORDER, arguments["order_id"])
    name = name_of(env, arguments)
    order_checks.rehearse(env, lambda: save(env, order, name))
    return fields_summary(
        env[MODEL_ORDER_TEMPLATE],
        [
            change(env._("Name"), "", name),
            change(env._("Customer"), "", (order.customer_id.name or "")),
        ],
        lines=[
            line(
                LINE_ADDED,
                order_line.product_id.display_name,
                [change(env._("Quantity"), "", f"{order_line.product_uom_qty:g}")],
            )
            for order_line in order._catalog_lines()
        ],
    )


@assistant_operation(
    "order_template.create",
    "Save the parameters and packages of an order as an order template of its customer, under the name the person "
    "gives, as the order's Save as template button does, to order them again later.",
    {
        "type": "object",
        "properties": {
            "order_id": {"type": "integer"},
            "name": {"type": "string", "description": "The template's name, as the person gave it"},
        },
        "required": ["order_id", "name"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    summary=save_summary,
    category="priority-orders",
    label=_lt("Saving an order template"),
    done_label=_lt("Saved an order template"),
    available=lambda env: works_with_templates(env) and env[MODEL_ORDER_TEMPLATE]._has_permission("create"),
    records=lambda env, arguments, data: [env[MODEL_ORDER_TEMPLATE].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "Template %(template)s of %(customer)s was saved.", template=data["name"], customer=data["customer"]
    ),
)
def save_template(env, arguments):
    order = find_readable(env, MODEL_ORDER, arguments["order_id"])
    return template_row(save(env, order, name_of(env, arguments)))
