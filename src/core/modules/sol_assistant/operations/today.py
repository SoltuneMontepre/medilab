"""The assistant's read of the person's day: their day on the operations board and the overview's counts, answered
by the methods the board, the overview and Medilab Mobile call."""

from datetime import UTC
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import assistant_operation
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.times import required_datetime
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_OPERATIONS_BOARD,
    MODEL_OVERVIEW,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)

# The fields of the board's rows the assistant reads; the board leaves out of them what the person's scope hides.
BOOKING_FIELDS = (
    "id",
    "code",
    "order_code",
    "parameter",
    "method",
    "machine",
    "location",
    "person",
    "department",
    "start",
    "end",
    "estimated_end",
    "status",
    "priority",
    "at_risk",
    "overrun",
    "missed",
)
TEST_FIELDS = (
    "id",
    "code",
    "parameter",
    "due",
    "priority",
    "at_risk",
    "urgent_reason",
    "status",
    "booking_start",
    "booking_end",
    "method",
    "machine",
    "person",
    "department",
    "result_status",
    "rejection_reason",
)
TIME_FIELDS = ("start", "end", "estimated_end", "due", "booking_start", "booking_end")
# The board's approvals that the documents waiting for the person's signature already count, so they are read once.
COUNTED_AS_SIGNATURES = frozenset({"change_requests"})

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_OVERVIEW, "get_overview_data"),
    *((MODEL_OPERATIONS_BOARD, name) for name in ("get_day_data", "_work_counts")),
    (MODEL_TASK, "_today_bounds"),
    (MODEL_PERSON, "_mobile_waiting"),
]


def local_time(value, zone):
    """A UTC date and time of the board as the person's local time, with its offset."""
    if not value:
        return value
    return required_datetime(value).replace(tzinfo=UTC).astimezone(zone).isoformat()


def rows(found, names, zone):
    """At most LIST_LIMIT rows with only the named fields, their times in the person's zone, and the count of all."""
    shown = [
        {name: local_time(row[name], zone) if name in TIME_FIELDS else row[name] for name in names if name in row}
        for row in found[:LIST_LIMIT]
    ]
    return {"count": len(found), "rows": shown}


def overview_counts(env):
    """The overview's counts by deadline and by document and status, as its screen shows them."""
    overview = env[MODEL_OVERVIEW].get_overview_data()
    return {
        "deadlines": [{"label": item["label"], "count": item["count"]} for item in overview["deadlines"]],
        "documents": [
            {
                "label": section["label"],
                "total": section["total"]["count"] if section["total"] else None,
                "statuses": [{"label": tile["label"], "count": tile["count"]} for tile in section["statuses"]],
            }
            for section in overview["sections"]
        ],
    }


@assistant_operation(
    "today.read",
    "The person's day: their bookings to start and those running, which ends today; the open sample tests past due, "
    "urgent or at risk in their scope; the documents waiting for their approval or signature; their task counts; and the "
    "overview's counts by deadline and status. Use it to suggest what to do today.",
    {"type": "object", "properties": {}, "additionalProperties": False},
    TIER_READ,
    category="today",
    label=_lt("Reading your day"),
    done_label=_lt("Read your day"),
    records=lambda env, arguments, data: [
        listed(env, MODEL_MACHINE_BOOKING, data["bookings_to_start"]["rows"]),
        listed(env, MODEL_MACHINE_BOOKING, data["bookings_running"]["rows"]),
        listed(env, MODEL_SAMPLE_TEST, data["tests_past_due_or_at_risk"]["rows"]),
    ],
)
def read_today(env, arguments):
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    day = env[MODEL_OPERATIONS_BOARD].get_day_data()
    _day_start, day_end = env[MODEL_TASK]._today_bounds()
    end_of_day = fields.Datetime.to_string(day_end)
    bookings = day.get("bookings", [])
    to_start = [row for row in bookings if row["status"] == "scheduled" and row["start"] and row["start"] < end_of_day]
    running = [
        {**row, "ends_today": bool(row["end"] and row["end"] < end_of_day)}
        for row in bookings
        if row["status"] == "in_progress"
    ]
    now = fields.Datetime.to_string(fields.Datetime.now())
    pressing = [
        row
        for row in day.get("tests", [])
        if row["at_risk"] or row["priority"] != "normal" or (row["due"] and row["due"] <= now)
    ]
    work = day.get("work") or env[MODEL_OPERATIONS_BOARD]._work_counts()
    return {
        "now": local_time(now, zone),
        "tasks": {name: work[name] for name in ("tasks", "overdue", "claimable")},
        "bookings_to_start": rows(to_start, BOOKING_FIELDS, zone),
        "bookings_running": rows(running, (*BOOKING_FIELDS, "ends_today"), zone),
        "tests_past_due_or_at_risk": rows(pressing, TEST_FIELDS, zone),
        "waiting_for_signature": env[MODEL_PERSON]._mobile_waiting(),
        "waiting_for_approval": {
            name: len(ids) for name, ids in work["approvals"].items() if name not in COUNTED_AS_SIGNATURES
        },
        "overview": overview_counts(env),
    }
