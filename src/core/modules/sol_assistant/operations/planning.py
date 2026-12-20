"""The assistant's reads for the people who plan a department's testing: the planning board's queue and what needs
attention, the due date check of a sample test, and a plan revision with its moves. Each is answered by the method
its screen calls and writes nothing."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.machines import page, utc_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PLAN_REVISION,
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST,
)

# What the planning board's queue shows of a test.
QUEUE_FIELDS = (
    "id",
    "code",
    "parameter",
    "status",
    "priority",
    "urgent_reason",
    "expected_return",
    "at_risk",
    "tester",
    "suggested_tester",
    "stage",
    "booking_status",
    "pinned",
    "booked_by",
    "machine",
    "method",
    "move_request",
    "move_reason",
)
# What it shows besides of a test that needs attention: why, what keeps it from a slot in time and the ways out the
# person may take.
ATTENTION_FIELDS = (*QUEUE_FIELDS, "attention", "bottleneck", "tester_not_free", "outsourcing_suggested", "ways_out")
QUEUE_TIMES = ("due", "start", "end", "previous_start")
# What the schedule diff shows of a move.
MOVE_FIELDS = ("code", "parameter", "method", "person", "priority", "pinned", "status", "consequence")
MOVE_TIMES = ("old_start", "old_end", "new_start", "new_end", "due")
REVISION_FIELDS = ("department_id", "kind", "status", "reason", "runs_saved", "continues", "can_decide", "can_approve")
REVISION_STATUSES = ("proposed", "applied", "rejected", "cancelled")

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_PLANNING_BOARD, "get_planning_data"),
    *(
        (MODEL_SAMPLE_TEST, name)
        for name in ("can_change_due_date", "_check_due_date", "_due_date_check_text", "_end_of_day", "due_date")
    ),
    (MODEL_PLAN_REVISION, "get_schedule_diff"),
    *((MODEL_PLAN_REVISION, name) for name in REVISION_FIELDS),
]

DEPARTMENT_ARGUMENT = {
    "type": "integer",
    "description": "The department's id, for a person who plans several; their own when left out",
}


def plan_of(env, arguments):
    """The planning board of the department, as its screen reads it; only for a person who plans one."""
    plan = env[MODEL_PLANNING_BOARD].get_planning_data(arguments.get("department_id", False))
    if not plan.get("allowed"):
        raise OperationRefused(env._("Only a person who plans a department's bookings reads its planning board."))
    return plan


def queue_row(row, names):
    return {
        **{name: row[name] for name in names if name in row},
        **{name: utc_time(row[name]) for name in QUEUE_TIMES},
    }


@assistant_operation(
    "planning.queue",
    "A department's planning queue as the Planning Board shows it: its open sample tests in the order the plan "
    "places them, each with its priority, internal due date, tester or the tester the plan holds for it, where it "
    "stands (stage) and its slot. Only for a person who plans a department. Returns at most 50 tests, the count "
    "of the tests the board lists, whether more wait than it lists, and the departments the person plans.",
    {
        "type": "object",
        "properties": {
            "department_id": DEPARTMENT_ARGUMENT,
            "offset": {"type": "integer", "minimum": 0, "description": "How many tests to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    category="planning",
    label=_lt("Reading the planning queue"),
    done_label=_lt("Read the planning queue"),
    records=lambda env, arguments, data: [listed(env, MODEL_SAMPLE_TEST, data["queue"]["rows"])],
)
def planning_queue(env, arguments):
    plan = plan_of(env, arguments)
    offset = arguments.get("offset", 0)
    queue = plan["queue"]
    return localized(
        env,
        {
            "department": plan["department"],
            "departments": plan["departments"],
            "queue": {
                "count": len(queue),
                "more_than_listed": plan["queue_limited"],
                "rows": [queue_row(row, QUEUE_FIELDS) for row in queue[offset : offset + LIST_LIMIT]],
            },
        },
    )


@assistant_operation(
    "planning.attention",
    "What needs the planner's attention in a department, as the Planning Board lists it: each test at risk, without "
    "a slot before its due date, whose tester is not free, whose booking missed its start or ran past its end, with "
    "why (attention), what keeps it from a slot in time (bottleneck) and the ways out the person may take; the "
    "push-backs waiting to move the department's bookings; and for the Lab Head the tests no department queues. "
    "Only for a person who plans a department.",
    {"type": "object", "properties": {"department_id": DEPARTMENT_ARGUMENT}, "additionalProperties": False},
    TIER_READ,
    category="planning",
    label=_lt("Reading what needs attention"),
    done_label=_lt("Read what needs attention"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_SAMPLE_TEST, data["needs_attention"]["rows"]),
        listed(env, MODEL_SAMPLE_TEST, data["no_department"]["rows"]),
        listed(env, MODEL_PLAN_REVISION, data["push_backs"]),
    ],
)
def planning_attention(env, arguments):
    plan = plan_of(env, arguments)
    return localized(
        env,
        {
            "department": plan["department"],
            "needs_attention": page([queue_row(row, ATTENTION_FIELDS) for row in plan["queue"] if row["attention"]]),
            "push_backs": plan["requests"],
            "no_department": page([{**row, "due": utc_time(row["due"])} for row in plan["unrouted"]]),
        },
    )


def due_date_of(env, test, text):
    """The due date to check, as MediLab keeps it: the end of a day of the laboratory, or a time of the person."""
    try:
        if len(text) == 10:
            return test._end_of_day(date.fromisoformat(text))
        local = datetime.strptime(text, "%Y-%m-%d %H:%M")
    except ValueError as error:
        raise OperationRefused(env._("The date must be written as YYYY-MM-DD or YYYY-MM-DD HH:MM.")) from error
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    return local.replace(tzinfo=zone).astimezone(UTC).replace(tzinfo=None)


@assistant_operation(
    "sample_test.check_due_date",
    "Check whether the laboratory can finish one sample test by a date, as the Change Due Date dialog does: a free "
    "slot (free), a slot that moving scheduled bookings would make free (moves), or neither (infeasible), with why "
    "or which bookings would move, and the earliest feasible date. It simulates and changes nothing. Only for the "
    "head of the department testing it or the Lab Head.",
    {
        "type": "object",
        "properties": {
            "sample_test_id": {"type": "integer", "description": "The sample test's id"},
            "date": {
                "type": "string",
                "description": "YYYY-MM-DD for the end of that day, or YYYY-MM-DD HH:MM in the person's time zone",
            },
        },
        "required": ["sample_test_id", "date"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="planning",
    label=_lt("Checking a due date"),
    done_label=_lt("Checked a due date"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE_TEST].browse(data["sample_test"]["id"])],
)
def check_due_date(env, arguments):
    test = find_readable(env, MODEL_SAMPLE_TEST, arguments["sample_test_id"])
    if not test.can_change_due_date:
        raise OperationRefused(
            env._(
                "Only the head of the department testing %s, or the Lab Head, checks its due date, while it waits "
                "or is tested.",
                test.display_name,
            )
        )
    due = due_date_of(env, test, arguments["date"])
    check = test._check_due_date(due)
    return localized(
        env,
        {
            "sample_test": {"id": test.id, "name": test.display_name},
            "date": utc_time(due),
            "internal_due_date": utc_time(test.due_date),
            "answer": ("moves" if check.moves else "free") if check.feasible else "infeasible",
            # The subcontractor's turnaround of an outsourced test is not simulated.
            "simulated": test.status != "outsourced",
            "bookings_that_would_move": len(check.moves),
            # sudo: the dialog words the check with the names of the department's bookings, as its head reads them.
            "explanation": test.sudo()._due_date_check_text(check),
            "earliest_feasible": utc_time(check.earliest),
        },
    )


@assistant_operation(
    "plan_revision.list",
    "The plan revisions the person may read, the proposed ones by default: each with its department, what it is for "
    "(urgent work, combined runs or a push-back), its reason and whether the person approves or rejects it. Returns "
    "at most 50 with the count of all.",
    {
        "type": "object",
        "properties": {"status": {"type": "string", "enum": list(REVISION_STATUSES)}},
        "additionalProperties": False,
    },
    TIER_READ,
    category="planning",
    label=_lt("Reading plan revisions"),
    done_label=_lt("Read plan revisions"),
    records=lambda env, arguments, data: [listed(env, MODEL_PLAN_REVISION, data["revisions"])],
)
def list_revisions(env, arguments):
    revisions = env[MODEL_PLAN_REVISION]
    domain = [("status", "=", arguments.get("status", "proposed"))]
    found = revisions.search(domain, limit=LIST_LIMIT)
    return {"count": revisions.search_count(domain), "revisions": [revision_values(revision) for revision in found]}


def revision_values(revision):
    """A plan revision as its form shows it; reading the fields refuses those hidden from the person."""
    values = revision.read(REVISION_FIELDS)[0]
    return {
        "id": revision.id,
        "department": values["department_id"][1],
        "kind": values["kind"],
        "kind_label": selection_label(revision, "kind", values["kind"]),
        "status": values["status"],
        "status_label": selection_label(revision, "status", values["status"]),
        "reason": values["reason"] or "",
        "runs_saved": values["runs_saved"],
        "calculation_continues": values["continues"],
        "can_approve": values["can_approve"],
        "can_reject": values["can_decide"],
    }


@assistant_operation(
    "plan_revision.read",
    "One plan revision by its id, as its schedule diff shows it: each booking it moves with its slot before and "
    "after, whether the move is proposed, approved, applied, held back or in conflict with a pinned booking, and "
    "whether it is safe, a risk to its internal due date or a conflict; and the counts of urgent bookings, moves, "
    "held-back moves, conflicts, deadlines at risk, runs saved and the longest shift in minutes. Returns at most 50 "
    "moves with the count of all.",
    {
        "type": "object",
        "properties": {"revision_id": {"type": "integer", "description": "The plan revision's id"}},
        "required": ["revision_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="planning",
    label=_lt("Reading a plan revision"),
    done_label=_lt("Read a plan revision"),
    records=lambda env, arguments, data: [
        env[MODEL_PLAN_REVISION].browse(data["id"]),
        env[MODEL_MACHINE_BOOKING].browse([row["booking_id"] for row in data["moves"]["rows"]]),
    ],
)
def read_revision(env, arguments):
    revision = find_readable(env, MODEL_PLAN_REVISION, arguments["revision_id"])
    diff = revision.get_schedule_diff()
    machines = {machine["id"]: machine["name"] for machine in diff["machines"]}
    moves = [
        {
            "booking_id": move["booking_id"],
            **{name: move[name] for name in MOVE_FIELDS},
            "from_machine": machines.get(move["previous_machine_id"], ""),
            "to_machine": machines.get(move["machine_id"], ""),
            **{name: utc_time(move[name]) for name in MOVE_TIMES},
        }
        for move in diff["moves"]
    ]
    return localized(env, {**revision_values(revision), "counts": diff["summary"], "moves": page(moves)})
