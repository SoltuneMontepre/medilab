"""Changes to a machine booking that its form makes, as the person: cancelling one not started, moving one of a
department by hand, which pins it, taking back a move request and rescheduling a missed start for the department.
Every slot and every refusal is the scheduler's."""

from datetime import timedelta

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.bookings import CATEGORY as OWN_CATEGORY
from odoo.addons.sol_assistant.operations.bookings import (
    PLACE_PROPERTIES,
    asked_start,
    booking_answer,
    booking_of,
    slot_refusal,
)
from odoo.addons.sol_assistant.operations.planning_changes import (
    BOOKING_ARGUMENT,
    CATEGORY,
    planned_booking,
    schedule_card,
    slot,
    slot_preview,
    worked_out,
)
from odoo.addons.sol_assistant.operations.sample_tests import me
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING
from odoo.addons.sol_laboratory.models.testing.machine_booking import HORIZON_DAYS
from odoo.addons.sol_laboratory.models.testing.machine_booking_book_preview import (
    VERDICT_CONFLICT,
    VERDICT_FREE,
    VERDICT_JOINS,
    VERDICT_LATE,
)

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    *(
        (MODEL_MACHINE_BOOKING, name)
        for name in (
            "action_cancel",
            "action_reschedule",
            "action_take_back_move",
            "_check_adjustable",
            "_check_permission",
            "_free_slot",
            "_room_steps",
            "starts_at",
            "ends_at",
            "status",
            "is_missed",
            "is_pinned",
            "has_move_request",
            "requested_start",
            "person_id",
            "machine_id",
            "sample_test_id.parameter_method_id",
            "sample_test_id.sample_id",
        )
    ),
]


def the_booking(env, arguments, data):
    return [env[MODEL_MACHINE_BOOKING].browse(data["id"])]


def not_scheduled(env, booking):
    """What applies to a booking that is not scheduled, which is the only one cancelled or moved."""
    if booking.status == "proposed":
        return env._(
            "%s is a proposed slot of the plan and reserves nothing: book it for its tester with booking.book_for, or "
            "return a pinned one to the plan with booking.return_to_plan.",
            booking.display_name,
        )
    if booking.status == "in_progress":
        return env._(
            "%s is being measured, so it is neither cancelled nor moved: its tester finishes it or reports an overrun.",
            booking.display_name,
        )
    return env._(
        "%(booking)s is %(status)s; nothing changes.",
        booking=booking.display_name,
        status=selection_label(booking, "status", booking.status).lower(),
    )


def booking_to_cancel(env, arguments):
    """The booking to cancel: the person's own, or one of a department they plan, scheduled and not started, as the
    form's Cancel Booking allows."""
    found = env[MODEL_MACHINE_BOOKING].sudo().browse(arguments["booking_id"]).exists()
    booking = booking_of(env, arguments) if found and found.person_id == me(env) else planned_booking(env, arguments)
    booking._check_adjustable()
    if booking.status != "scheduled":
        raise OperationRefused(not_scheduled(env, booking))
    return booking


def cancel_tier(env, arguments):
    """Cancelling one's own booking is the person's to do; cancelling another tester's asks first."""
    return TIER_WRITE if booking_to_cancel(env, arguments).person_id == me(env) else TIER_CONFIRM


def cancel_summary(env, arguments):
    booking = booking_to_cancel(env, arguments)
    return fields_summary(
        booking,
        [
            change(
                env._("Status"),
                selection_label(booking, "status", booking.status),
                selection_label(booking, "status", "cancelled"),
            ),
            change(env._("Slot"), f"{spoken_time(env, booking.starts_at)} – {spoken_time(env, booking.ends_at)}", ""),
            booking.person_id != me(env) and change(env._("Tester"), "", booking.person_id.name),
            change(env._("Sample test"), "", env._("Goes back to the plan to be booked again")),
        ],
    )


@assistant_operation(
    "booking.cancel",
    "Cancel a scheduled booking that has not started, as the booking form's Cancel Booking does: the person's own, or, "
    "for a head of department or the Lab Head, one of a department they plan. The slot is freed and the sample test "
    "goes back to the plan to be booked again; the test itself is not cancelled. A proposed booking reserves nothing "
    "and a booking being measured is not cancelled.",
    {
        "type": "object",
        "properties": {
            "booking_id": {
                "type": "integer",
                "description": "The booking's id, from booking.list for the person's own, or planning.queue",
            }
        },
        "required": ["booking_id"],
        "additionalProperties": False,
    },
    cancel_tier,
    summary=cancel_summary,
    label=_lt("Cancelling a booking"),
    done_label=_lt("Cancelled a booking"),
    records=the_booking,
    confirmation=lambda env, arguments, data: env._(
        "%s was cancelled; its sample test went back to the plan.",
        env[MODEL_MACHINE_BOOKING].browse(data["id"]).display_name,
    ),
    category=OWN_CATEGORY,
)
def cancel_booking(env, arguments):
    booking = booking_to_cancel(env, arguments)
    booking.action_cancel()
    return booking_answer(booking)


MOVE_ARGUMENTS = {
    "type": "object",
    "properties": {"booking_id": BOOKING_ARGUMENT, **PLACE_PROPERTIES},
    "required": ["booking_id"],
    "additionalProperties": False,
}


def checked_slot(env, booking, arguments):
    """The start the person asked for on the booking's machine and Book Machine's verdict on it, which writes nothing.
    A slot that is not free is refused with the free slots instead."""
    length = booking.ends_at - booking.starts_at
    start, end = asked_start(env, booking, length, arguments)
    if not start:
        return None, None, False
    preview = slot_preview(env, booking, booking.machine_id, booking.person_id, start)
    if preview["verdict"] == VERDICT_CONFLICT:
        raise OperationRefused(slot_refusal(env, booking, booking.machine_id, length, preview, end))
    if preview["verdict"] not in (VERDICT_FREE, VERDICT_JOINS, VERDICT_LATE):
        raise OperationRefused(preview.get("message") or env._("The slot could not be checked."))
    return start, preview, bool(end)


def department_booking(env, arguments):
    """A booking of a department the person plans and may edit, which is someone else's: one's own moves with
    booking.book or booking.reschedule."""
    booking = planned_booking(env, arguments)
    booking._check_permission("edit")
    if booking.person_id == me(env):
        raise OperationRefused(
            env._(
                "%s is your own booking: move it with booking.book, or booking.reschedule when its start passed.",
                booking.display_name,
            )
        )
    return booking


def booking_to_move(env, arguments):
    """The scheduled booking, not started and not missed, and the slot the person moves it to."""
    booking = department_booking(env, arguments)
    if booking.status != "scheduled":
        raise OperationRefused(not_scheduled(env, booking))
    if booking.is_missed:
        raise OperationRefused(
            env._(
                "%s was missed: its start passed without being started. Reschedule it with booking.reschedule_for.",
                booking.display_name,
            )
        )
    start, preview, by_end = checked_slot(env, booking, arguments)
    if not start or preview is None:
        raise OperationRefused(env._("Give the start or the end the person asked for."))
    return booking, start, preview, by_end


def moved_card(env, booking, start, end, preview, by_end, late):
    """The card of one booking moving by hand: its slot before and after, and the pin it gets."""
    move = {
        "record": {"model": MODEL_MACHINE_BOOKING, "id": booking.id, "name": booking.display_name},
        "machine": booking.machine_id.display_name or "",
        "from": slot(booking.starts_at, booking.ends_at),
        "to": slot(start, end),
        "state": "at_risk" if late else "safe",
    }
    warnings = [{"text": preview["message"], "acknowledge": True}] if late else []
    check = preview["message"] if preview else env._("The earliest slot free now for its tester, machine and rooms.")
    return schedule_card(
        env,
        booking,
        [
            change(env._("Tester"), "", booking.person_id.name),
            change(env._("Pinned"), env._("Yes") if booking.is_pinned else env._("No"), env._("Yes")),
        ],
        [move],
        {"shifted": 1, "held_back": 0, "conflicts": 0, "at_risk": int(late)},
        warnings,
    ) | {"work": worked_out(env, start, end, by_end, check)}


def move_summary(env, arguments):
    booking, start, preview, by_end = booking_to_move(env, arguments)
    end = start + (booking.ends_at - booking.starts_at)
    return moved_card(env, booking, start, end, preview, by_end, preview["verdict"] == VERDICT_LATE)


def moved(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    return env._(
        "%(booking)s now starts %(when)s and is pinned there.",
        booking=booking.display_name,
        when=spoken_time(env, booking.starts_at),
    )


@assistant_operation(
    "booking.move",
    "Move a tester's scheduled booking that has not started, of a department the person plans, to the start or the "
    "end the person gave on the same machine, as saving a new start on the booking's form does. The head of the "
    "booking's department or the Lab Head moves it, and the move pins it there. The slot is checked by the "
    "scheduler; one that is not free is refused with free slots instead.",
    MOVE_ARGUMENTS,
    TIER_CONFIRM,
    summary=move_summary,
    label=_lt("Moving a booking"),
    done_label=_lt("Moved a booking"),
    records=the_booking,
    confirmation=moved,
    category=CATEGORY,
)
def move_booking(env, arguments):
    booking, start, _preview, _by_end = booking_to_move(env, arguments)
    booking.write({"starts_at": start})
    return booking_answer(booking)


def missed_booking(env, arguments):
    """A tester's missed booking of a department the person plans, and its new start: the one asked, checked by Book
    Machine, or else the earliest slot free now, found as the form's Reschedule finds it."""
    booking = department_booking(env, arguments)
    if not booking.is_missed:
        raise OperationRefused(
            env._(
                "%s was not missed; move a scheduled booking with booking.move.",
                booking.display_name,
            )
            if booking.status == "scheduled"
            else not_scheduled(env, booking)
        )
    start, preview, by_end = checked_slot(env, booking, arguments)
    if start:
        return booking, start, preview, by_end
    way = booking.sample_test_id.parameter_method_id
    found = booking._free_slot(
        booking.machine_id,
        booking.ends_at - booking.starts_at,
        booking.person_id,
        fields.Datetime.now() + timedelta(days=HORIZON_DAYS),
        ignore=booking,
        rooms=booking._room_steps(way),
        way=way,
        sample=booking.sample_test_id.sample_id,
    )
    if not found:
        raise OperationRefused(
            env._(
                "No slot is free for %(booking)s in the next %(days)s days; tell the person.",
                booking=booking.display_name,
                days=HORIZON_DAYS,
            )
        )
    return booking, found, None, False


def reschedule_summary(env, arguments):
    booking, start, preview, by_end = missed_booking(env, arguments)
    end = start + (booking.ends_at - booking.starts_at)
    late = bool(preview) and preview["verdict"] == VERDICT_LATE
    return moved_card(env, booking, start, end, preview, by_end, late)


@assistant_operation(
    "booking.reschedule_for",
    "Reschedule a tester's missed booking, whose start passed without being started, of a department the person "
    "plans: to the start or the end the person gave, or, only when they gave no time, to the earliest slot free now "
    "for its tester, machine and rooms, as the booking form's Reschedule does. The head of the booking's department "
    "or the Lab Head does it, and the booking is pinned there. One's own missed booking uses booking.reschedule.",
    MOVE_ARGUMENTS,
    TIER_CONFIRM,
    summary=reschedule_summary,
    label=_lt("Rescheduling a missed booking"),
    done_label=_lt("Rescheduled a missed booking"),
    records=the_booking,
    confirmation=moved,
    category=CATEGORY,
)
def reschedule_for(env, arguments):
    booking, start, _preview, _by_end = missed_booking(env, arguments)
    if arguments.get("start") or arguments.get("end"):
        booking.write({"starts_at": start})
    else:
        booking.action_reschedule()
    return booking_answer(booking)


def waiting_move(env, arguments):
    """The person's own booking whose move waits for the Lab Head."""
    booking = booking_of(env, arguments)
    if not booking.has_move_request:
        raise OperationRefused(env._("%s has no move waiting.", booking.display_name))
    return booking


def take_back_summary(env, arguments):
    booking = waiting_move(env, arguments)
    return fields_summary(
        booking,
        [
            change(env._("Move asked"), spoken_time(env, booking.requested_start), ""),
            change(env._("Slot kept"), "", spoken_time(env, booking.starts_at)),
        ],
    )


@assistant_operation(
    "booking.take_back_move",
    "Take back the person's own request to move a reserved booking while it waits for the Lab Head, as the booking "
    "form's Take Back Move does: the booking keeps its slot.",
    {
        "type": "object",
        "properties": {"booking_id": {"type": "integer", "description": "The person's booking, from booking.list"}},
        "required": ["booking_id"],
        "additionalProperties": False,
    },
    TIER_WRITE,
    summary=take_back_summary,
    label=_lt("Taking back a move request"),
    done_label=_lt("Took back a move request"),
    records=the_booking,
    confirmation=lambda env, arguments, data: env._(
        "Your move request was taken back; %(booking)s keeps %(when)s.",
        booking=env[MODEL_MACHINE_BOOKING].browse(data["id"]).display_name,
        when=spoken_time(env, env[MODEL_MACHINE_BOOKING].browse(data["id"]).starts_at),
    ),
    category=OWN_CATEGORY,
)
def take_back_move(env, arguments):
    booking = waiting_move(env, arguments)
    booking.action_take_back_move()
    return booking_answer(booking)
