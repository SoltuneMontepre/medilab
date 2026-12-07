"""The assistant's reads and changes of the person's own machine bookings, through the operations board's rows, Book
Machine with its own check of the slot, the overrun report and the rescheduling of a missed start."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_READ, TIER_WRITE
from odoo.addons.sol_assistant.operations.sample_tests import local_utc, me
from odoo.addons.sol_assistant.operations.today import local_time
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.records import listed
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE,
    MODEL_OPERATIONS_BOARD,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import EARLIEST_FREE_HORIZON, HORIZON_DAYS
from odoo.addons.sol_laboratory.models.testing.machine_booking_book_preview import (
    VERDICT_CONFLICT,
    VERDICT_FREE,
    VERDICT_JOINS,
    VERDICT_LATE,
)
from odoo.addons.sol_laboratory.models.testing.operations_board import SCOPE_PERSONAL

CATEGORY = "machines-workload"
# The fields of the board's rows of the person's bookings the assistant reads.
ROW_FIELDS = (
    "id",
    "test_id",
    "code",
    "parameter",
    "method",
    "machine",
    "location",
    "start",
    "end",
    "estimated_end",
    "due",
    "status",
    "priority",
    "at_risk",
    "pinned",
    "missed",
    "overrun",
    "has_move_request",
    "can_start",
    "can_book",
    "can_enter_result",
)
TIME_FIELDS = ("start", "end", "estimated_end", "due")
PERIODS = ("today", "week")

_lt = LazyTranslate(__name__)


def booking_of(env, arguments):
    """The booking named, which must be the person's own."""
    booking = find_readable(env, MODEL_MACHINE_BOOKING, arguments["booking_id"])
    if booking.person_id != me(env):
        raise OperationRefused(env._("%s is not your booking.", booking.display_name))
    return booking


def period_bounds(env, period, zone):
    """The start of the person's day and the end of the day, or of the week up to Sunday, in UTC."""
    start, end = env[MODEL_TASK]._today_bounds()
    if period == "week":
        end += timedelta(days=6 - fields.Date.context_today(env[MODEL_TASK].with_context(tz=zone.key)).weekday())
    return start, end


@assistant_operation(
    "booking.list",
    "List the person's own machine bookings today or this week, as the operations board shows them: the test's lab "
    "code and parameter, the method, machine and room, start, end, due date and status, and whether each is missed, "
    "past its end, waiting for a move or can be started or booked again. Returns at most 50 with the count of all.",
    {
        "type": "object",
        "properties": {"period": {"type": "string", "enum": list(PERIODS)}},
        "required": ["period"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading your bookings"),
    done_label=_lt("Read your bookings"),
    records=lambda env, arguments, data: [listed(env, MODEL_MACHINE_BOOKING, data["bookings"])],
    category=CATEGORY,
)
def list_bookings(env, arguments):
    board = env[MODEL_OPERATIONS_BOARD]
    zone = ZoneInfo(env.user.tz or env.company.tz or "UTC")
    start, end = period_bounds(env, arguments["period"], zone)
    now = fields.Datetime.now()
    found = board._board_bookings(SCOPE_PERSONAL, start, end).sorted(lambda booking: booking.starts_at or now)
    shown = []
    for booking in found[:LIST_LIMIT]:
        row = board._booking_row(booking, now)
        shown.append(
            {name: local_time(row[name], zone) if name in TIME_FIELDS else row[name] for name in ROW_FIELDS}
            | {"status": selection_label(booking, "status", row["status"])}
        )
    return {"count": len(found), "bookings": shown}


BOOK_ARGUMENTS = {
    "type": "object",
    "properties": {
        "booking_id": {"type": "integer", "description": "The person's booking, from booking.list"},
        "start": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
        "machine_id": {
            "type": "integer",
            "description": "Another machine linked to the booking's testing method, from record.find; the booking's "
            "own when left out",
        },
        "reason": {"type": "string", "description": "Why a booking already reserved moves, which its move asks for"},
    },
    "required": ["booking_id", "start"],
    "additionalProperties": False,
}


def booking_slot(env, arguments):
    """The booking, the machine and the start chosen, and Book Machine's verdict on them, which writes nothing."""
    booking = booking_of(env, arguments)
    booking._check_bookable_again()
    wizard = env[MODEL_MACHINE_BOOKING_BOOK].new({"booking_id": booking.id})
    machine = booking.machine_id
    if arguments.get("machine_id"):
        machine = env[MODEL_MACHINE].browse(arguments["machine_id"])
        if machine not in wizard.available_machine_ids:
            raise OperationRefused(
                env._(
                    "That machine is not linked to the testing method of %(booking)s; it can use %(machines)s.",
                    booking=booking.display_name,
                    machines=", ".join(wizard.available_machine_ids.mapped("display_name")),
                )
            )
    start = local_utc(env, arguments["start"], env._("The start"))
    preview = env[MODEL_MACHINE_BOOKING_BOOK].get_preview(
        booking.id, machine.id, booking.person_id.id, fields.Datetime.to_string(start)
    )
    if preview["verdict"] == VERDICT_CONFLICT:
        earliest = preview.get("earliest")
        if earliest:
            raise OperationRefused(
                env._(
                    "%(why)s The earliest free start is %(when)s.",
                    why=preview["message"],
                    when=spoken_time(env, fields.Datetime.to_datetime(earliest)),
                )
            )
        raise OperationRefused(
            env._(
                "%(why)s No free start was found in the next %(days)s days.",
                why=preview["message"],
                days=EARLIEST_FREE_HORIZON.days,
            )
        )
    if preview["verdict"] not in (VERDICT_FREE, VERDICT_JOINS, VERDICT_LATE):
        raise OperationRefused(preview.get("message") or env._("The slot cannot be checked."))
    if booking.status == "scheduled" and not booking.can_book and not arguments.get("reason"):
        raise OperationRefused(env._("Moving a reserved booking asks the Lab Head, with a reason. Ask the person why."))
    return booking, machine, start, preview


def book_tier(env, arguments):
    """A free slot of the person's own proposed booking is theirs to take; one their head or the Lab Head approves
    asks them first."""
    booking, _machine, _start, preview = booking_slot(env, arguments)
    reserved_at_once = booking.status == "proposed" and preview["verdict"] != VERDICT_LATE
    return TIER_WRITE if reserved_at_once or booking.can_book else TIER_CONFIRM


def book_summary(env, arguments):
    booking, machine, start, preview = booking_slot(env, arguments)
    return fields_summary(
        booking,
        [
            change(env._("Machine"), booking.machine_id.display_name, machine.display_name),
            change(env._("Start"), booking.starts_at and spoken_time(env, booking.starts_at), spoken_time(env, start)),
            change(env._("Slot"), "", preview["message"]),
            preview.get("approval") and change(env._("Approval"), "", preview["approval"]),
            arguments.get("reason") and change(env._("Reason"), "", arguments["reason"]),
        ],
    )


def booked(env, arguments, data):
    """Where the booking stands now: reserved, waiting for the head, or its move waiting for the Lab Head."""
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    if booking.has_move_request:
        return env._(
            "Your request to move %(booking)s to %(when)s waits for the Lab Head; you keep its slot until then.",
            booking=booking.display_name,
            when=spoken_time(env, booking.requested_start),
        )
    when = spoken_time(env, booking.starts_at)
    if booking.status == "scheduled":
        return env._(
            "%(booking)s is booked on %(machine)s %(when)s.",
            booking=booking.display_name,
            machine=booking.machine_id.display_name or "",
            when=when,
        )
    return env._("%(booking)s waits for your head's approval for %(when)s.", booking=booking.display_name, when=when)


def booking_answer(booking):
    """The booking as the board shows it after a change."""
    return {
        "id": booking.id,
        "status": selection_label(booking, "status", booking.status),
        "start": booking.starts_at and fields.Datetime.to_string(booking.starts_at),
        "end": booking.ends_at and fields.Datetime.to_string(booking.ends_at),
        "machine": booking.machine_id.display_name or "",
        "estimated_end": booking.estimated_end and fields.Datetime.to_string(booking.estimated_end),
    }


@assistant_operation(
    "booking.book",
    "Book a slot, and another machine linked to its method when the person asks, for one of the person's own bookings "
    "that has not started. A free slot that ends by the due date is reserved at once; a later one waits for the head; "
    "a reserved booking only asks the Lab Head to move it, with a reason, and keeps its slot until then.",
    BOOK_ARGUMENTS,
    book_tier,
    summary=book_summary,
    label=_lt("Booking a machine"),
    done_label=_lt("Booked a machine"),
    records=lambda env, arguments, data: [env[MODEL_MACHINE_BOOKING].browse(data["id"])],
    confirmation=booked,
    category=CATEGORY,
)
def book_slot(env, arguments):
    booking, machine, start, _preview = booking_slot(env, arguments)
    env[MODEL_MACHINE_BOOKING_BOOK].create(
        {
            "booking_id": booking.id,
            "person_id": booking.person_id.id,
            "machine_id": machine.id,
            "starts_at": start,
            "move_reason": arguments.get("reason"),
        }
    ).action_confirm()
    return booking_answer(booking)


OVERRUN_ARGUMENTS = {
    "type": "object",
    "properties": {
        "booking_id": {"type": "integer", "description": "The person's measurement past its end, from booking.list"},
        "estimated_end": {
            "type": "string",
            "description": "When it is expected to end, YYYY-MM-DD HH:MM in the person's time zone; left out when the "
            "person cannot tell",
        },
        "note": {"type": "string", "description": "Why the measurement runs on"},
    },
    "required": ["booking_id"],
    "additionalProperties": False,
}


def overrun_of(env, arguments):
    booking = booking_of(env, arguments)
    if not booking.can_report_overrun:
        raise OperationRefused(env._("Only a measurement of yours in progress past its end has an overrun to report."))
    end = arguments.get("estimated_end") and local_utc(env, arguments["estimated_end"], env._("The estimated end"))
    return booking, end


def overrun_summary(env, arguments):
    booking, end = overrun_of(env, arguments)
    state = "extended" if booking.can_review_overrun and end else "unknown" if booking.can_review_overrun else None
    return fields_summary(
        booking,
        [
            change(
                env._("Overrun"),
                selection_label(booking, "overrun_state", booking.overrun_state),
                selection_label(booking, "overrun_state", state or "awaiting_review"),
            ),
            change(env._("Expected end"), "", spoken_time(env, end) if end else env._("Cannot be estimated yet")),
            arguments.get("note") and change(env._("Note"), "", arguments["note"]),
        ],
    )


def overrun_reported(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    if not booking.estimated_end:
        return env._("%s is reported as running on with no estimated end.", booking.display_name)
    return env._(
        "%(booking)s is reported to end %(when)s.",
        booking=booking.display_name,
        when=spoken_time(env, booking.estimated_end),
    )


@assistant_operation(
    "booking.report_overrun",
    "Report when one of the person's measurements past its end is expected to end, or that they cannot tell, with a "
    "note; the head of department reviews it and the machine is held until then.",
    OVERRUN_ARGUMENTS,
    TIER_WRITE,
    summary=overrun_summary,
    label=_lt("Reporting an overrun"),
    done_label=_lt("Reported an overrun"),
    records=lambda env, arguments, data: [env[MODEL_MACHINE_BOOKING].browse(data["id"])],
    confirmation=overrun_reported,
    category=CATEGORY,
)
def report_overrun(env, arguments):
    booking, end = overrun_of(env, arguments)
    env[MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE].create(
        {
            "booking_id": booking.id,
            "estimated_end": end or False,
            "cannot_estimate": not end,
            "note": arguments.get("note"),
        }
    ).action_confirm()
    return booking_answer(booking)


def missed_of(env, arguments):
    """The person's missed booking and the earliest slot free now for them, its machine and rooms, found as
    rescheduling finds it."""
    booking = booking_of(env, arguments)
    if not booking.is_missed:
        raise OperationRefused(env._("Only a scheduled booking whose start has passed can be rescheduled."))
    way = booking.sample_test_id.parameter_method_id
    slot = booking._free_slot(
        booking.machine_id,
        booking.ends_at - booking.starts_at,
        booking.person_id,
        fields.Datetime.now() + timedelta(days=HORIZON_DAYS),
        ignore=booking,
        rooms=booking._room_steps(way),
        way=way,
        sample=booking.sample_test_id.sample_id,
    )
    if not slot:
        raise OperationRefused(
            env._(
                "No slot is free for %(booking)s in the next %(days)s days; ask the head of the department.",
                booking=booking.display_name,
                days=HORIZON_DAYS,
            )
        )
    return booking, slot


def reschedule_summary(env, arguments):
    booking, slot = missed_of(env, arguments)
    return fields_summary(
        booking,
        [change(env._("Start"), spoken_time(env, booking.starts_at), spoken_time(env, slot))],
    )


@assistant_operation(
    "booking.reschedule",
    "Move one of the person's missed bookings, whose start passed without being started, to the earliest slot free "
    "now for them, its machine and its rooms.",
    {
        "type": "object",
        "properties": {"booking_id": {"type": "integer", "description": "The person's missed booking"}},
        "required": ["booking_id"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    summary=reschedule_summary,
    label=_lt("Rescheduling a booking"),
    done_label=_lt("Rescheduled a booking"),
    records=lambda env, arguments, data: [env[MODEL_MACHINE_BOOKING].browse(data["id"])],
    confirmation=lambda env, arguments, data: env._(
        "%(booking)s now starts %(when)s.",
        booking=env[MODEL_MACHINE_BOOKING].browse(data["id"]).display_name,
        when=spoken_time(env, env[MODEL_MACHINE_BOOKING].browse(data["id"]).starts_at),
    ),
    category=CATEGORY,
)
def reschedule_booking(env, arguments):
    booking, _slot = missed_of(env, arguments)
    booking.action_reschedule()
    return booking_answer(booking)
