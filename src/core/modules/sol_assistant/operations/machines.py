"""The assistant's reads of the machines: their live status as the Machine Status screen shows it, and one machine's
coming runs and service as the operations board shows them beside its timeline."""

from datetime import UTC

from odoo import fields
from odoo.fields import Domain
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_READ
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE, MODEL_MACHINE_BOOKING, MODEL_OPERATIONS_BOARD

# The live states each filter of the Machine Status screen shows.
STATUS_FILTERS = {
    "available": ("available",),
    "busy": ("busy", "overrun"),
    "past_end": ("overrun",),
    "out_of_use": ("maintenance", "calibration_overdue", "under_repair", "retired"),
}
# What a card of the Machine Status screen shows.
STATUS_FIELDS = (
    "code",
    "name",
    "location_id",
    "availability_state",
    "current_run_summary",
    "next_available_at",
    "next_booking_at",
    "service_warning",
)
# What the board shows of a booking in the person's scope; one outside it shows only when its machine is taken.
RUN_FIELDS = (
    "id",
    "code",
    "parameter",
    "method",
    "person",
    "department",
    "status",
    "priority",
    "at_risk",
    "pinned",
    "missed",
    "overrun",
)

_lt = LazyTranslate(__name__)


def utc_time(value):
    """A date and time MediLab keeps in UTC, written so that the answer gives it in the person's time zone."""
    return fields.Datetime.to_datetime(value).replace(tzinfo=UTC).isoformat() if value else False


def page(rows):
    """At most LIST_LIMIT rows with the count of all."""
    return {"count": len(rows), "rows": rows[:LIST_LIMIT]}


@assistant_operation(
    "machine.status",
    "The live status of the machines as the Machine Status screen shows it: each machine's state now, the runs on it "
    "as method and samples of capacity, when it is next free, its next run and its calibration or maintenance "
    "warning. Optionally only the machines available, busy, past the end of a run or out of use. Returns at most 50 "
    "machines with the count of all.",
    {
        "type": "object",
        "properties": {
            "state": {"type": "string", "enum": list(STATUS_FILTERS), "description": "Only machines in this state"},
            "offset": {"type": "integer", "minimum": 0, "description": "How many machines to skip, for the next page"},
        },
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading the machines' status"),
    done_label=_lt("Read the machines' status"),
    records=lambda env, arguments, data: [listed(env, MODEL_MACHINE, data["machines"])],
)
def machine_status(env, arguments):
    machines = env[MODEL_MACHINE]
    states = STATUS_FILTERS.get(arguments.get("state", ""))
    domain = Domain("availability_state", "in", states) if states else Domain.TRUE
    found = machines.search(domain, offset=arguments.get("offset", 0), limit=LIST_LIMIT)
    rows = [
        {
            "id": row["id"],
            "code": row["code"] or "",
            "name": row["name"],
            "location": row["location_id"][1] if row["location_id"] else "",
            "state": row["availability_state"],
            "state_label": selection_label(machines, "availability_state", row["availability_state"]),
            "running_now": row["current_run_summary"] or "",
            "free_from": row["availability_state"] != "available" and utc_time(row["next_available_at"]),
            "next_run": utc_time(row["next_booking_at"]),
            "service_warning": row["service_warning"] or "",
        }
        # Reading the fields refuses the live status to a person the screen hides it from.
        for row in found.read(STATUS_FIELDS)
    ]
    return localized(env, {"count": machines.search_count(domain), "machines": rows})


def board_run(row):
    """A booking of the board's timeline: what the person's scope shows of it, or only its slot."""
    shown = {name: row[name] for name in RUN_FIELDS if name in row} if row["own"] else {"taken": True}
    return {**shown, "start": utc_time(row["start"]), "end": utc_time(row["end"]), "status": row["status"]}


@assistant_operation(
    "machine.schedule",
    "One machine by its id, as the operations board shows it: its state now, the runs on it, when it is next free, "
    "its calibration and maintenance dates and warnings, its planned downtime, and its bookings from today over the "
    "coming 7 days in order of time. A booking outside the person's scope shows only that the machine is taken.",
    {
        "type": "object",
        "properties": {"machine_id": {"type": "integer", "description": "The machine's id, from record.find"}},
        "required": ["machine_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading a machine's schedule"),
    done_label=_lt("Read a machine's schedule"),
    records=lambda env, arguments, data: [
        env[MODEL_MACHINE].browse(data["machine"]["id"]),
        listed(env, MODEL_MACHINE_BOOKING, [row for row in data["bookings"]["rows"] if "id" in row]),
    ],
)
def machine_schedule(env, arguments):
    machine = find_readable(env, MODEL_MACHINE, arguments["machine_id"])
    board = env[MODEL_OPERATIONS_BOARD].get_board_data()
    card = next((card for card in board.get("machines", ()) if card["id"] == machine.id), None)
    if not card:
        raise OperationRefused(env._("%s is not among the machines of your operations board.", machine.display_name))
    runs = sorted(
        (row for row in board["timeline"] if row["machine_id"] == machine.id and row["start"]),
        key=lambda row: row["start"],
    )
    return localized(
        env,
        {
            "machine": {
                "id": machine.id,
                "code": card["code"] or "",
                "name": card["name"],
                "location": card["location"],
                "department": card["department"],
                "state": card["state"],
                "state_label": selection_label(machine, "availability_state", card["state"]),
                "running_now": [
                    {**run, "start": utc_time(run["start"]), "end": utc_time(run["end"])} for run in card["run"]
                ],
                "free_from": utc_time(card["free_at"]),
                "out_of_use_until": utc_time(card["until"]),
                "next_run": utc_time(card["next_booking"]),
                "calibration_due": card["calibration_date"],
                "maintenance_due": card["maintenance_date"],
                "service_warning": card["service_warning"],
                "booking_warnings": card["warnings"],
            },
            "downtime": [
                {"name": service["name"], "start": utc_time(service["start"]), "end": utc_time(service["end"])}
                for service in card["downtimes"]
            ],
            "bookings": page([board_run(row) for row in runs]),
        },
    )
