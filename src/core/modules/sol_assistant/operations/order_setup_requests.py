"""Sales asking the departments to complete the setup of an order's ways of testing, as the order's Ask the head of
department button does when the laboratory cannot perform the order. Sales reads the departments asked, never a way, a
machine or a tester."""

from odoo.tools import format_list
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.commerce import MODEL_ORDER
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.order_changes import ORDER_ARGUMENTS, done, the_order
from odoo.addons.sol_assistant.operations.orders import order_detail, order_of, works_with_orders
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import change, fields_summary
from odoo.addons.sol_laboratory.constants.models import MODEL_PARAMETER_METHOD

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_ORDER, "way_setup_needed"),
    (MODEL_ORDER, "way_setup_waiting"),
    (MODEL_ORDER, "_ways_to_set_up"),
    (MODEL_ORDER, "action_ask_way_setup"),
    (MODEL_PARAMETER_METHOD, "department_id"),
    (MODEL_PARAMETER_METHOD, "_setup_asked"),
]


def departments(env, ways):
    return format_list(env, ways.department_id.mapped("display_name"))


def to_ask(env, arguments):
    """The order and the departments still to ask, refused as the order hides its button."""
    order = order_of(env, arguments)
    order.check_access("write")
    if not order.way_setup_needed:
        raise OperationRefused(
            order.way_setup_waiting
            or env._(
                "Order %s has nothing to ask the departments: its ways are set up, or what it lacks is not theirs "
                "to set.",
                order.name,
            )
        )
    ways = order._ways_to_set_up()
    return order, ways - ways._setup_asked()


def ask_summary(env, arguments):
    order, ways = to_ask(env, arguments)
    return fields_summary(order, [change(env._("Setup asked of"), "", departments(env, ways))])


@assistant_operation(
    "order.ask_way_setup",
    "Ask the heads of the departments to complete the setup of an order's ways of testing, as the order's Ask the head "
    "of department button does, when order.feasibility says the laboratory cannot perform it because a way lacks a "
    "person authorized for its parameter or how long it takes. Each department gets a task, once per way. A way "
    "without a standard turnaround is not asked here: the administrator sets it.",
    ORDER_ARGUMENTS,
    TIER_CONFIRM,
    summary=ask_summary,
    category="priority-orders",
    label=_lt("Asking for the setup of an order's tests"),
    done_label=_lt("Asked for the setup of an order's tests"),
    available=works_with_orders,
    records=the_order,
    confirmation=lambda env, arguments, data: env._(
        "Order %(order)s: %(waiting)s", order=done(env, data).name, waiting=done(env, data).way_setup_waiting or ""
    ),
)
def ask_way_setup(env, arguments):
    order, _ways = to_ask(env, arguments)
    order.action_ask_way_setup()
    return {**order_detail(order), "setup_waiting": order.way_setup_waiting or ""}
