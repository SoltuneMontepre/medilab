"""The assistant's read of the lab workload: the rows and bookings of the Lab Workload timeline over a day, a week or
a month, and for a view by department the load the operations board shows of each department today."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.operations.machines import page, utc_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_OPERATIONS_BOARD,
    MODEL_PERSON,
)

# The field of a booking each view of the timeline has its rows by, and the model of those rows.
VIEWS = {
    "machine": ("machine_id", MODEL_MACHINE),
    "tester": ("person_id", MODEL_PERSON),
    "department": ("department_id", MODEL_DEPARTMENT),
}
PERIODS = ("day", "week", "month")
# The bookings the timeline opens on: those not finished.
OPEN_BOOKINGS = Domain("status", "in", ("proposed", "scheduled", "in_progress"))
# The filters of the Lab Workload screen, as its search view defines them.
FILTERS = {
    "urgent": Domain("sample_test_id.marked_urgent", "=", True)
    | Domain("sample_test_id.sample_id.request_id.priority", "!=", False),
    "at_risk": Domain("sample_test_id.at_risk", "=", True),
    "past_end": Domain("status", "=", "in_progress") & Domain("overrun_state", "!=", False),
    "proposed": Domain("status", "=", "proposed"),
    "pinned": Domain("is_pinned", "=", True),
}
# What the timeline shows of a booking.
BOOKING_FIELDS = (
    "display_name",
    "machine_id",
    "person_id",
    "department_id",
    "method_id",
    "status",
    "starts_at",
    "ends_at",
    "due_date",
    "priority",
    "at_risk",
    "is_pinned",
)
# What the operations board shows of a department's load today.
LOAD_FIELDS = (
    "name",
    "bookings",
    "minutes",
    "running",
    "testers",
    "pressing",
    "tests_in_progress",
    "unassigned_tests",
    "overdue_tests",
    "at_risk_tests",
    "machine_count",
    "unavailable_machines",
    "pressure",
)

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_MACHINE_BOOKING, "get_timeline_rows"),
    *((MODEL_MACHINE_BOOKING, name) for name in (*BOOKING_FIELDS, "overrun_state", "sample_test_id")),
    (MODEL_OPERATIONS_BOARD, "get_board_data"),
]


def period_days(env, period, day):
    """The first day of the period the timeline shows around a day, and the day after its last: the day, its week
    from Monday or its month."""
    if day:
        try:
            first = date.fromisoformat(day)
        except ValueError as error:
            raise OperationRefused(env._("The date must be written as YYYY-MM-DD.")) from error
    else:
        first = datetime.now(person_zone(env)).date()
    if period == "day":
        return first, first + timedelta(days=1)
    if period == "week":
        first -= timedelta(days=first.weekday())
        return first, first + timedelta(days=7)
    first = first.replace(day=1)
    return first, (first + timedelta(days=31)).replace(day=1)


def person_zone(env):
    return ZoneInfo(env.user.tz or env.company.tz or "UTC")


def day_start(env, day):
    """The start of a day of the person, as MediLab keeps it."""
    return datetime.combine(day, time.min, tzinfo=person_zone(env)).astimezone(UTC).replace(tzinfo=None)


def name_of(value):
    """The name of a record a read gives as its id and name."""
    return value[1] if value else ""


@assistant_operation(
    "workload.read",
    "The lab workload as the Lab Workload timeline shows it: the machines, testers or departments of the person's "
    "scope, each with what it does now and how many bookings it has in the period, and the bookings not finished of "
    "a day, a week from Monday or a month, in order of time. Optionally only the bookings that are urgent, at risk, "
    "past their end, proposed or pinned. By department it also gives each department's load today from the "
    "operations board. Returns at most 50 rows and 50 bookings with the count of all.",
    {
        "type": "object",
        "properties": {
            "by": {"type": "string", "enum": list(VIEWS), "description": "The rows of the timeline"},
            "period": {"type": "string", "enum": list(PERIODS)},
            "date": {"type": "string", "description": "A day of the period as YYYY-MM-DD; today when left out"},
            "only": {"type": "string", "enum": list(FILTERS), "description": "Only these bookings"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many bookings to skip, for the next page"},
        },
        "required": ["by", "period"],
        "additionalProperties": False,
    },
    TIER_READ,
    category="machines-workload",
    label=_lt("Reading the lab workload"),
    done_label=_lt("Read the lab workload"),
    records=lambda env, arguments, data: [
        listed(env, VIEWS[arguments["by"]][1], data["rows"]["rows"]),
        listed(env, MODEL_MACHINE_BOOKING, data["bookings"]["rows"]),
    ],
)
def read_workload(env, arguments):
    bookings = env[MODEL_MACHINE_BOOKING]
    row_field, _row_model = VIEWS[arguments["by"]]
    first, after = period_days(env, arguments["period"], arguments.get("date"))
    domain = (
        OPEN_BOOKINGS
        & Domain("starts_at", "<", day_start(env, after))
        & Domain("ends_at", ">", day_start(env, first))
        & FILTERS.get(arguments.get("only", ""), Domain.TRUE)
    )
    shown = bookings.search(domain, order="starts_at, id", offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    per_row = {record.id: count for record, count in bookings._read_group(domain, [row_field], ["__count"])}
    rows = [
        {
            "id": row["id"],
            "name": row["label"],
            **({"state": row["state"]} if "state" in row else {}),
            **({"state_label": row["state_label"]} if "state_label" in row else {}),
            **({"running_now": row["detail"]} if "detail" in row else {}),
            **({"free_from": utc_time(row["free_at"])} if "free_at" in row else {}),
            "bookings": per_row.get(row["id"], 0),
        }
        for row in bookings.get_timeline_rows(row_field)
    ]
    answer = {
        "by": arguments["by"],
        "from": first.isoformat(),
        "to": (after - timedelta(days=1)).isoformat(),
        "rows": page(rows),
        "bookings": {
            "count": bookings.search_count(domain),
            "rows": [
                {
                    "id": row["id"],
                    "name": row["display_name"],
                    "machine": name_of(row["machine_id"]),
                    "tester": name_of(row["person_id"]),
                    "department": name_of(row["department_id"]),
                    "method": name_of(row["method_id"]),
                    "status": row["status"],
                    "status_label": selection_label(bookings, "status", row["status"]),
                    "start": utc_time(row["starts_at"]),
                    "end": utc_time(row["ends_at"]),
                    "due": utc_time(row["due_date"]),
                    "priority": row["priority"] or "normal",
                    "at_risk": row["at_risk"],
                    "pinned": row["is_pinned"],
                }
                for row in shown.read(BOOKING_FIELDS)
            ],
        },
    }
    if arguments["by"] == "department":
        load = env[MODEL_OPERATIONS_BOARD].get_board_data().get("departments", [])
        answer["load_today"] = [{name: row[name] for name in LOAD_FIELDS} for row in load]
    return localized(env, answer)
