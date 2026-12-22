"""The assistant's reads of an order's feasibility and priority request, where E-commerce is installed: the two
answers and the priority check as the order shows them to Sales, and a priority review with its changes as the Head
of Laboratory reads it. Each reads what the screen shows and checks nothing again."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.machines import page, utc_time
from odoo.addons.sol_assistant.services.operations import assistant_operation, find_readable, installed
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TEST_REQUEST

# E-commerce's models, named by their model since the assistant does not depend on E-commerce.
MODEL_SALE_ORDER = "sale.order"
MODEL_PRIORITY_REVIEW = "medilab.priority.review"
MODEL_PRIORITY_REVIEW_MOVE = "medilab.priority.review.move"

# What the order shows Sales of whether the laboratory can perform it and finish it in time: the answers and their
# reason groups, never what blocks it.
FEASIBILITY_FIELDS = (
    "name",
    "state",
    "requested_date",
    "committed_date",
    "expected_collection_date",
    "can_perform",
    "can_perform_reason",
    "in_time",
    "in_time_reason",
    "unmarked_tests",
    "waiting_agreement_count",
    "waiting_agreement_day",
    "preempted_test_count",
    "preempted_earliest_date",
    "preempted_no_date_note",
)
# What the order's priority card shows Sales of the last check of the schedule: never the changes.
PRIORITY_FIELDS = (
    "name",
    "state",
    "priority_request",
    "requested_date",
    "committed_date",
    "priority_impact",
    "priority_earliest_date",
    "priority_stale",
    "priority_review_status",
    "priority_review_note",
    "priority_approval_path",
    "priority_outcome",
    "priority_next",
)
REVIEW_FIELDS = (
    "order_name",
    "requested_by_id",
    "requested_date",
    "earliest_date",
    "impact",
    "status",
    "incoming_count",
    "shifted_count",
    "at_risk_count",
    "commitment_count",
    "decision_note",
    "decided_by_id",
    "decided_at",
    "can_decide",
)
CHANGE_FIELDS = (
    "kind",
    "label",
    "department_id",
    "previous_machine_id",
    "previous_starts_at",
    "previous_ends_at",
    "machine_id",
    "starts_at",
    "ends_at",
    "due_date",
)
REVIEW_STATUSES = ("pending", "approved", "refused", "cancelled")

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *((MODEL_SALE_ORDER, name) for name in (*FEASIBILITY_FIELDS, *PRIORITY_FIELDS)),
    *((MODEL_SALE_ORDER, name) for name in ("turnaround_days", "_test_items", "_test_ways", "_collection_start")),
    *((MODEL_TEST_REQUEST, name) for name in ("_date_after_working_days", "_earliest_return")),
    (MODEL_SAMPLE_TEST, "_local_day"),
    *((MODEL_PRIORITY_REVIEW, name) for name in (*REVIEW_FIELDS, "move_ids")),
    *((MODEL_PRIORITY_REVIEW_MOVE, name) for name in CHANGE_FIELDS),
]

commerce = installed("sol_commerce")

ORDER_ARGUMENTS = {
    "type": "object",
    "properties": {"order_id": {"type": "integer", "description": "The order's id, from record.find"}},
    "required": ["order_id"],
    "additionalProperties": False,
}


def reviews_open(env):
    """Whether the person may open priority reviews, where E-commerce is installed."""
    return commerce(env) and env[MODEL_PRIORITY_REVIEW].has_access("read")


def day(value):
    return fields.Date.to_string(value) if value else False


def name_of(value):
    """The name of a record a read gives as its id and name."""
    return value[1] if value else ""


def order_values(env, arguments, names):
    """The order's fields as the person reads them on its form; reading refuses those hidden from them."""
    order = find_readable(env, MODEL_SALE_ORDER, arguments["order_id"])
    return order, order.read(names)[0]


@assistant_operation(
    "order.feasibility",
    "An order's two feasibility answers as the order shows them: whether the laboratory can perform every test and "
    "whether it finishes in time for the date the order answers for, each yes, no or not yet assessable, with its "
    "reason group and what to do; how many tests print without the accreditation mark; and for a confirmed order how "
    "many tests wait for the customer's agreement to a later date or lost their booking to priority work, with the "
    "day they would finish. A confirmed order shows the answers only once its expected return date changed.",
    ORDER_ARGUMENTS,
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading an order's feasibility"),
    done_label=_lt("Read an order's feasibility"),
    available=commerce,
    records=lambda env, arguments, data: [env[MODEL_SALE_ORDER].browse(data["id"])],
)
def order_feasibility(env, arguments):
    order, values = order_values(env, arguments, FEASIBILITY_FIELDS)
    return {
        "id": order.id,
        "name": values["name"],
        "state": selection_label(order, "state", values["state"]),
        "requested_date": day(values["requested_date"]),
        "expected_return_date": day(values["committed_date"]),
        "expected_pickup_day": day(values["expected_collection_date"]),
        "can_be_performed": values["can_perform"],
        "can_be_performed_reason": values["can_perform_reason"] or "",
        "in_time": values["in_time"],
        "in_time_reason": values["in_time_reason"] or "",
        "tests_without_mark": values["unmarked_tests"],
        "waiting_for_agreement": {
            "tests": values["waiting_agreement_count"],
            "last_finishes_on": day(values["waiting_agreement_day"]),
        },
        "lost_booking_to_priority_work": {
            "tests": values["preempted_test_count"],
            "earliest_return_date": day(values["preempted_earliest_date"]),
            "note": values["preempted_no_date_note"] or "",
        },
    }


@assistant_operation(
    "order.earliest_pickup",
    "The earliest day the samples of an order can be picked up or brought in, and the day its results would be ready: "
    "the schedule is simulated for every test of the order from that day, with the testers, machines and rooms the "
    "work needs. Call it when the person leaves the pickup or drop-off day to you, such as 'the earliest day is fine', "
    "then set that day with order.update in the same turn. It changes and reserves nothing.",
    ORDER_ARGUMENTS,
    TIER_READ,
    category="priority-orders",
    label=_lt("Checking the schedule for the earliest pickup"),
    done_label=_lt("Checked the schedule for the earliest pickup"),
    available=commerce,
    records=lambda env, arguments, data: [env[MODEL_SALE_ORDER].browse(data["id"])],
)
def earliest_pickup(env, arguments):
    order = find_readable(env, MODEL_SALE_ORDER, arguments["order_id"])
    # sudo: the working calendar and the laboratory's bookings, of which only the two days are answered.
    planned = order.sudo()
    requests = planned.env[MODEL_TEST_REQUEST]
    today = planned.env[MODEL_SAMPLE_TEST]._local_day(fields.Datetime.now())
    pickup = requests._date_after_working_days(today, 1)
    items = [(key, way) for key, way, _sample_type in planned._test_items()]
    estimate = requests._earliest_return(
        planned._test_ways(), planned._collection_start(pickup), planned.turnaround_days, strict=True, items=items
    )
    ready = estimate["date"] if items else False
    return {
        "id": order.id,
        "name": order.name,
        "earliest_pickup_day": day(pickup),
        "results_ready_on": day(ready),
        "note": "" if ready else env._("The laboratory's schedule gives no result day for this order yet."),
    }


@assistant_operation(
    "order.priority_check",
    "An order's priority request as its priority card shows it: the impact of the last check of the schedule (fits "
    "the schedule, moves other work, affects other customers or cannot be met), the earliest date the laboratory can "
    "return the results, whether the order changed since the check, the Head of Laboratory's review and note, how "
    "an accepted request was decided, and what Sales does next. It reads the last check and checks nothing again.",
    ORDER_ARGUMENTS,
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading a priority request"),
    done_label=_lt("Read a priority request"),
    available=commerce,
    records=lambda env, arguments, data: [env[MODEL_SALE_ORDER].browse(data["id"])],
)
def order_priority_check(env, arguments):
    order, values = order_values(env, arguments, PRIORITY_FIELDS)
    return {
        "id": order.id,
        "name": values["name"],
        "state": selection_label(order, "state", values["state"]),
        "priority_request": selection_label(order, "priority_request", values["priority_request"]),
        "requested_date": day(values["requested_date"]),
        "expected_return_date": day(values["committed_date"]),
        "impact": values["priority_impact"],
        "impact_label": selection_label(order, "priority_impact", values["priority_impact"]),
        "earliest_date": day(values["priority_earliest_date"]),
        "changed_since_check": values["priority_stale"],
        "review": selection_label(order, "priority_review_status", values["priority_review_status"]),
        "review_note": values["priority_review_note"] or "",
        "accepted_by": selection_label(order, "priority_approval_path", values["priority_approval_path"]),
        "what_happens_next": values["priority_outcome"] or "",
        "next_step": values["priority_next"],
    }


def review_values(review):
    """A priority review as its form shows it, without its changes."""
    values = review.read(REVIEW_FIELDS)[0]
    return {
        "id": review.id,
        "order": values["order_name"] or "",
        "requested_by": name_of(values["requested_by_id"]),
        "requested_date": day(values["requested_date"]),
        "earliest_date": day(values["earliest_date"]),
        "impact": values["impact"],
        "impact_label": selection_label(review, "impact", values["impact"]),
        "status": values["status"],
        "status_label": selection_label(review, "status", values["status"]),
        "new_tests": values["incoming_count"],
        "moved_in_time": values["shifted_count"],
        "moved_late": values["at_risk_count"],
        "scheduled_moved": values["commitment_count"],
        "note_to_sales": values["decision_note"] or "",
        "decided_by": name_of(values["decided_by_id"]),
        "decided_at": utc_time(values["decided_at"]),
        "can_decide": values["can_decide"],
    }


@assistant_operation(
    "priority_review.list",
    "The priority reviews the person may open, those waiting for the Head of Laboratory by default: each with its "
    "order, requested and earliest dates, impact and how many tests it places and moves. Returns at most 50 with "
    "the count of all.",
    {
        "type": "object",
        "properties": {"status": {"type": "string", "enum": list(REVIEW_STATUSES)}},
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading priority reviews"),
    done_label=_lt("Read priority reviews"),
    available=reviews_open,
    records=lambda env, arguments, data: [listed(env, MODEL_PRIORITY_REVIEW, data["reviews"])],
)
def list_priority_reviews(env, arguments):
    reviews = env[MODEL_PRIORITY_REVIEW]
    domain = [("status", "=", arguments.get("status", "pending"))]
    found = reviews.search(domain, limit=LIST_LIMIT)
    return localized(
        env, {"count": reviews.search_count(domain), "reviews": [review_values(review) for review in found]}
    )


@assistant_operation(
    "priority_review.read",
    "One priority review by its id, as the Head of Laboratory reads it: its order, dates, impact and decision, and "
    "its changes, the order's own tests and each other test placed later with its slot before and after, its "
    "internal due date and whether it stays in time, moves past its due date or is a scheduled booking that moves. "
    "Returns at most 50 changes with the count of all.",
    {
        "type": "object",
        "properties": {"review_id": {"type": "integer", "description": "The priority review's id"}},
        "required": ["review_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="priority-orders",
    label=_lt("Reading a priority review"),
    done_label=_lt("Read a priority review"),
    available=reviews_open,
    records=lambda env, arguments, data: [env[MODEL_PRIORITY_REVIEW].browse(data["id"])],
)
def read_priority_review(env, arguments):
    review = find_readable(env, MODEL_PRIORITY_REVIEW, arguments["review_id"])
    moves = review.move_ids
    changes = [
        {
            "kind": row["kind"],
            "kind_label": selection_label(moves, "kind", row["kind"]),
            "test": row["label"],
            "department": name_of(row["department_id"]),
            "from_machine": name_of(row["previous_machine_id"]),
            "old_start": utc_time(row["previous_starts_at"]),
            "old_end": utc_time(row["previous_ends_at"]),
            "to_machine": name_of(row["machine_id"]),
            "new_start": utc_time(row["starts_at"]),
            "new_end": utc_time(row["ends_at"]),
            "due": utc_time(row["due_date"]),
        }
        for row in moves.read(CHANGE_FIELDS)
    ]
    return localized(
        env,
        {
            **review_values(review),
            "departments": sorted({change["department"] for change in changes if change["department"]}),
            "changes": page(changes),
        },
    )
