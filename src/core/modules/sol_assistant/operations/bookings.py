"""The assistant's reads and changes of the person's own machine bookings, through the operations board's rows, Book
Machine with its own check of the slot, the overrun report and the rescheduling of a missed start. A time the person
gives is never ignored: a slot is placed by its start, or by its end with the start worked out from the booking's
length, and which change applies follows the booking's state."""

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
from odoo.addons.sol_laboratory.models.testing.machine_booking import (
    EARLIEST_FREE_HORIZON,
    HORIZON_DAYS,
    SLOT_MINUTES,
)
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

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    (MODEL_TASK, "_today_bounds"),
    *((MODEL_OPERATIONS_BOARD, name) for name in ("_board_bookings", "_booking_row")),
    *(
        (MODEL_MACHINE_BOOKING, name)
        for name in (
            "_check_bookable_again",
            "_free_slot",
            "_method_length",
            "_move",
            "_proposed_way",
            "_room_steps",
            "action_reschedule",
            "can_book",
            "has_move_request",
            "is_missed",
            "machine_id",
            "person_id",
            "sample_test_id",
            "status",
        )
    ),
    *(
        (MODEL_MACHINE_BOOKING_BOOK, name)
        for name in (
            "action_confirm",
            "available_machine_ids",
            "booking_id",
            "get_preview",
            "machine_id",
            "move_reason",
            "person_id",
            "starts_at",
        )
    ),
    *((MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE, name) for name in ("booking_id", "cannot_estimate", "estimated_end")),
]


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


PLACE_PROPERTIES = {
    "start": {
        "type": "string",
        "description": "When it starts, YYYY-MM-DD HH:MM in the person's time zone, when the person gave a start",
    },
    "end": {
        "type": "string",
        "description": "When it ends, YYYY-MM-DD HH:MM in the person's time zone, when the person gave an end, such as "
        "will run until 17:00; MediLab works out the start from the booking's length. Never both start and end",
    },
}
BOOK_ARGUMENTS = {
    "type": "object",
    "properties": {
        "booking_id": {"type": "integer", "description": "The person's booking, from booking.list"},
        **PLACE_PROPERTIES,
        "machine_id": {
            "type": "integer",
            "description": "Another machine linked to the booking's testing method, from record.find; the booking's "
            "own when left out",
        },
        "reason": {"type": "string", "description": "Why a booking already reserved moves, which its move asks for"},
    },
    "required": ["booking_id"],
    "additionalProperties": False,
}


def length_text(env, length):
    """A booking's length as hours and minutes, such as 2 h or 1 h 30 min."""
    minutes = int(length.total_seconds() // 60)
    hours, minutes = divmod(minutes, 60)
    if hours and minutes:
        return env._("%(hours)s h %(minutes)s min", hours=hours, minutes=minutes)
    return env._("%s h", hours) if hours else env._("%s min", minutes)


def asked_start(env, booking, length, arguments):
    """The start the person asked for: as written, or worked out from the end they gave as Book Machine reckons the
    booking: the end less its length, on the scheduler's slot boundary so it still ends by then. None when they gave
    neither, with the end asked."""
    if arguments.get("start") and arguments.get("end"):
        raise OperationRefused(env._("Give the start or the end the person asked for, not both."))
    if arguments.get("start"):
        return local_utc(env, arguments["start"], env._("The start")), None
    if not arguments.get("end"):
        return None, None
    end = local_utc(env, arguments["end"], env._("The end"))
    if not length:
        raise OperationRefused(
            env._(
                "%s has no length on its machine yet, so its start cannot be worked out from an end.",
                booking.display_name,
            )
        )
    start = end - length
    start -= timedelta(minutes=start.minute % SLOT_MINUTES, seconds=start.second, microseconds=start.microsecond)
    if start < fields.Datetime.now():
        raise OperationRefused(
            env._(
                "%(booking)s takes %(length)s, so to end %(end)s it would have to start %(start)s, which has passed. "
                "Tell the person and ask what they want instead.",
                booking=booking.display_name,
                length=length_text(env, length),
                end=spoken_time(env, end),
                start=spoken_time(env, start),
            )
        )
    return start, end


def slot_refusal(env, booking, machine, length, preview, end):
    """Why the slot asked is not free, in the scheduler's words, with the slots it offers instead for the person to
    choose: the earliest that still ends by the end asked, and the earliest free start after the slot asked."""
    choices = []
    if end:
        sudo = booking.sudo()
        way = sudo._proposed_way()
        by_end = sudo._free_slot(
            machine,
            length,
            sudo.person_id,
            end,
            ignore=sudo,
            rooms=sudo._room_steps(way),
            way=way,
            sample=sudo.sample_test_id.sample_id,
        )
        if by_end:
            choices.append(
                env._(
                    "from %(start)s, ending %(end)s",
                    start=spoken_time(env, by_end),
                    end=spoken_time(env, by_end + length),
                )
            )
    earliest = preview.get("earliest")
    if earliest:
        earliest = fields.Datetime.to_datetime(earliest)
        choices.append(
            env._(
                "from %(start)s, ending %(end)s",
                start=spoken_time(env, earliest),
                end=spoken_time(env, earliest + length),
            )
        )
    if not choices:
        return env._(
            "%(why)s No free slot was found in the next %(days)s days. Tell the person; nothing was moved.",
            why=preview["message"],
            days=EARLIEST_FREE_HORIZON.days,
        )
    return env._(
        "%(why)s Free instead: %(choices)s. Ask the person which they want, as a question with these choices; nothing "
        "was moved.",
        why=preview["message"],
        choices="; ".join(choices),
    )


def state_refusal(env, booking):
    """Which change fits the booking's state, when it is not the one asked: an overrun for a measurement in
    progress, a reschedule for a missed start, a booking for one not started."""
    if booking.status == "in_progress":
        return env._(
            "%s is being measured. When the person says how long it will run, report the overrun with "
            "booking.report_overrun and the end they gave.",
            booking.display_name,
        )
    if booking.is_missed:
        return env._(
            "%s was missed: its start passed without being started. Move it with booking.reschedule and the start or "
            "end the person gave.",
            booking.display_name,
        )
    return env._(
        "%s has not started and its start has not passed. Move it with booking.book and the start or end the person "
        "gave.",
        booking.display_name,
    )


def booking_slot(env, arguments):
    """The booking, the machine and the start chosen, and Book Machine's verdict on them, which writes nothing."""
    booking = booking_of(env, arguments)
    if booking.status == "in_progress" or booking.is_missed:
        raise OperationRefused(state_refusal(env, booking))
    booking._check_bookable_again()
    wizard = env[MODEL_MACHINE_BOOKING_BOOK].new({"booking_id": booking.id})
    machine = booking.machine_id
    if arguments.get("machine_id"):
        machine = env[MODEL_MACHINE].browse(arguments["machine_id"])
        if machine not in wizard.available_machine_ids._origin:
            raise OperationRefused(
                env._(
                    "That machine is not linked to the testing method of %(booking)s; it can use %(machines)s.",
                    booking=booking.display_name,
                    machines=", ".join(wizard.available_machine_ids._origin.mapped("display_name")),
                )
            )
    sudo = booking.sudo()
    length = sudo._method_length(machine, sudo._proposed_way())
    start, end = asked_start(env, booking, length, arguments)
    if not start:
        raise OperationRefused(env._("Give the start or the end the person asked for."))
    preview = slot_preview(env, booking, machine, start)
    if preview["verdict"] == VERDICT_CONFLICT:
        raise OperationRefused(slot_refusal(env, booking, machine, length, preview, end))
    if preview["verdict"] not in (VERDICT_FREE, VERDICT_JOINS, VERDICT_LATE):
        raise OperationRefused(preview.get("message") or env._("The slot cannot be checked."))
    if booking.status == "scheduled" and not booking.can_book and not arguments.get("reason"):
        raise OperationRefused(env._("Moving a reserved booking asks the Lab Head, with a reason. Ask the person why."))
    return booking, machine, start, preview


def slot_preview(env, booking, machine, start):
    """Book Machine's verdict on the slot, which writes nothing."""
    return env[MODEL_MACHINE_BOOKING_BOOK].get_preview(
        booking.id, machine.id, booking.person_id.id, fields.Datetime.to_string(start)
    )


def slot_changes(env, booking, machine, start, end):
    """The card's lines of a slot: the machine, both ends before and after, and the length."""
    return [
        change(
            env._("Machine"),
            "" if machine == booking.machine_id else booking.machine_id.display_name,
            machine.display_name,
        ),
        change(env._("Start"), booking.starts_at and spoken_time(env, booking.starts_at), spoken_time(env, start)),
        change(env._("End"), booking.ends_at and spoken_time(env, booking.ends_at), spoken_time(env, end)),
        change(env._("Length"), "", length_text(env, end - start)),
    ]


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
            *slot_changes(env, booking, machine, start, fields.Datetime.to_datetime(preview["end"])),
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
    "that has not started and whose start has not passed, at the start or the end the person gave. A free slot that "
    "ends by the due date is reserved at once; a later one waits for the head; a reserved booking only asks the Lab "
    "Head to move it, with a reason, and keeps its slot until then.",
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
    """The person's measurement past its end and the end they expect; a measurement still within its slot, or one not
    started, is refused with what applies instead."""
    booking = booking_of(env, arguments)
    end = arguments.get("estimated_end") and local_utc(env, arguments["estimated_end"], env._("The estimated end"))
    if booking.status != "in_progress":
        raise OperationRefused(state_refusal(env, booking))
    if not booking.can_report_overrun:
        if end and booking.ends_at and end <= booking.ends_at:
            raise OperationRefused(
                env._(
                    "%(booking)s is booked until %(booked)s, so it already ends by %(end)s; nothing needs reporting.",
                    booking=booking.display_name,
                    booked=spoken_time(env, booking.ends_at),
                    end=spoken_time(env, end),
                )
            )
        raise OperationRefused(
            env._(
                "%(booking)s is booked until %(booked)s; a measurement running longer is reported once that end has "
                "passed. Tell the person.",
                booking=booking.display_name,
                booked=spoken_time(env, booking.ends_at),
            )
        )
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
            change(
                env._("End"),
                spoken_time(env, booking.ends_at),
                spoken_time(env, end) if end else env._("Cannot be estimated yet"),
            ),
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
    "Report when one of the person's measurements in progress past its end is expected to end, as the end the person "
    "gave, or that they cannot tell, with a note; the head of department reviews it and the machine is held until "
    "then.",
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
    """The person's missed booking and its new start: the one asked, checked by Book Machine, or else the earliest slot
    free now for them, its machine and rooms, found as rescheduling finds it."""
    booking = booking_of(env, arguments)
    if not booking.is_missed:
        raise OperationRefused(state_refusal(env, booking))
    length = booking.ends_at - booking.starts_at
    start, end = asked_start(env, booking, length, arguments)
    if start:
        preview = slot_preview(env, booking, booking.machine_id, start)
        if preview["verdict"] == VERDICT_CONFLICT:
            raise OperationRefused(slot_refusal(env, booking, booking.machine_id, length, preview, end))
        if preview["verdict"] not in (VERDICT_FREE, VERDICT_JOINS, VERDICT_LATE):
            raise OperationRefused(preview.get("message") or env._("The slot cannot be checked."))
        return booking, start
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
        booking, slot_changes(env, booking, booking.machine_id, slot, slot + (booking.ends_at - booking.starts_at))
    )


@assistant_operation(
    "booking.reschedule",
    "Move one of the person's missed bookings, whose start passed without being started, to the start or the end the "
    "person gave, or, only when they gave no time, to the earliest slot free now for them, its machine and its rooms.",
    {
        "type": "object",
        "properties": {
            "booking_id": {"type": "integer", "description": "The person's missed booking"},
            **PLACE_PROPERTIES,
        },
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
    booking, slot = missed_of(env, arguments)
    if arguments.get("start") or arguments.get("end"):
        booking._move(slot, missed=True)
    else:
        booking.action_reschedule()
    return booking_answer(booking)
