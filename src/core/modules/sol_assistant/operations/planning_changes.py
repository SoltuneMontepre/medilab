"""The assistant's changes to a department's plan, each made by the method the planning board's button or dialog
calls, as the person: booking a slot for a tester, approving a booking or a move, returning a booking to the plan,
pushing back a machine's day, deciding a plan revision and assigning the suggested testers. Every slot and every
refusal is the scheduler's."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.bookings import (
    PLACE_PROPERTIES,
    asked_start,
    booking_answer,
    length_text,
    slot_changes,
)
from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.planning import DEPARTMENT_ARGUMENT, plan_of, read_revision
from odoo.addons.sol_assistant.operations.sample_tests import local_utc, me
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.parts.summaries import schedule, with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_MACHINE_BOOKING_MOVE_REFUSE,
    MODEL_MACHINE_BOOKING_PUSH,
    MODEL_PLAN_REVISION,
    MODEL_PLANNING_BOARD,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking import EARLIEST_FREE_HORIZON
from odoo.addons.sol_laboratory.models.testing.machine_booking_book_preview import (
    VERDICT_CONFLICT,
    VERDICT_FREE,
    VERDICT_JOINS,
    VERDICT_LATE,
)

CATEGORY = "planning"
# How the schedule diff names a move's consequence, as a schedule summary names it.
MOVE_STATES = {"safe": "safe", "risk": "at_risk", "conflict": "conflict"}
# A summary the panel draws as a list of records, each with its change.
SUMMARY_LIST = "list"
DECISION_APPROVE = "approve"
DECISION_REFUSE = "refuse"
DECISION_REJECT = "reject"

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *((MODEL_PLANNING_BOARD, name) for name in ("_planned_booking", "action_assign_suggested", "get_planning_data")),
    *(
        (MODEL_MACHINE_BOOKING, name)
        for name in (
            "_check_bookable_again",
            "action_approve",
            "_proposed_slot_is_available",
            "_check_decides_move",
            "_check_move_slot",
            "action_approve_move",
            "_check_adjustable",
            "action_return_to_plan",
            "is_pinned",
            "priority",
            "requested_start",
            "requested_machine_id",
            "move_reason",
            "move_ends_late",
            "task_id",
            "due_date",
        )
    ),
    *(
        (MODEL_MACHINE_BOOKING_BOOK, name)
        for name in (
            "get_preview",
            "action_confirm",
            "authorized_person_ids",
            "available_machine_ids",
            "reason_required",
        )
    ),
    (MODEL_MACHINE_BOOKING_MOVE_REFUSE, "action_refuse"),
    *(
        (MODEL_MACHINE_BOOKING_PUSH, name)
        for name in ("_push_plan", "action_request", "_urgent_length", "available_machine_ids", "shift_minutes")
    ),
    *((MODEL_PLAN_REVISION, name) for name in ("action_approve", "action_reject", "can_approve", "can_decide")),
]

BOOKING_ARGUMENT = {"type": "integer", "description": "The booking's id, from planning.queue or planning.attention"}


def planned_booking(env, arguments):
    """The booking named, of a department the person plans, read as the person."""
    found = env[MODEL_PLANNING_BOARD]._planned_booking(arguments["booking_id"])
    return env[MODEL_MACHINE_BOOKING].browse(found.id)


def the_booking(env, arguments, data):
    return [env[MODEL_MACHINE_BOOKING].browse(data["id"])]


def schedule_card(env, record, changes, moves, counts, warnings=()):
    """A schedule summary of the record with the values the card lists above its moves, at most LIST_LIMIT moves and
    the count of all."""
    listed = fields_summary(record, changes)
    card = schedule(listed["document"], moves[:LIST_LIMIT], counts)
    return localized(env, with_warnings({**card, "changes": listed["changes"], "moves_count": len(moves)}, warnings))


def slot(start, end):
    return {"start": utc_time(start), "end": utc_time(end)}


def tester_slot(env, arguments):
    """The proposed booking, the tester, the machine and the start chosen, and Book Machine's verdict on them, which
    writes nothing. A slot that is not free, or that ends after the due date, is refused as the dialog says it."""
    booking = planned_booking(env, arguments)
    if booking.status != "proposed":
        raise OperationRefused(
            env._("%s is not a proposed booking; a reserved one moves through a plan revision.", booking.display_name)
        )
    booking._check_bookable_again()
    wizard = env[MODEL_MACHINE_BOOKING_BOOK].new({"booking_id": booking.id, "person_id": arguments["person_id"]})
    person = wizard.authorized_person_ids._origin.filtered(lambda item: item.id == arguments["person_id"])
    if not person:
        raise OperationRefused(
            env._(
                "That person is not authorized to test %(booking)s in its department; it can go to %(people)s.",
                booking=booking.display_name,
                people=", ".join(wizard.authorized_person_ids._origin.mapped("name")) or env._("nobody yet"),
            )
        )
    machine = booking.machine_id
    if arguments.get("machine_id"):
        machine = env[MODEL_MACHINE].browse(arguments["machine_id"])
        if machine not in wizard.available_machine_ids._origin:
            raise OperationRefused(
                env._(
                    "That machine is not linked to the method of %(booking)s; its machines are %(machines)s.",
                    booking=booking.display_name,
                    machines=", ".join(wizard.available_machine_ids._origin.mapped("display_name")),
                )
            )
    if wizard.reason_required and not (arguments.get("reason") or "").strip():
        raise OperationRefused(
            env._(
                "%(booking)s is assigned to %(assignee)s; ask the person why it moves to %(person)s.",
                booking=booking.display_name,
                assignee=booking.task_id.assignee_id.name,
                person=person.name,
            )
        )
    start, end = asked_start(env, booking, run_length(env, booking, machine, person, arguments), arguments)
    if not start:
        raise OperationRefused(env._("Give the start or the end the person asked for."))
    preview = slot_preview(env, booking, machine, person, start)
    verdict = preview["verdict"]
    if verdict == VERDICT_CONFLICT:
        raise OperationRefused(free_instead(env, preview))
    if verdict == VERDICT_LATE:
        raise OperationRefused(
            env._("%s Change the test's internal due date first, or choose an earlier start.", preview["message"])
        )
    if verdict not in (VERDICT_FREE, VERDICT_JOINS):
        raise OperationRefused(preview.get("message") or env._("The slot could not be checked."))
    return booking, person, machine, start, preview, bool(end)


def slot_preview(env, booking, machine, person, start):
    """Book Machine's verdict on the slot for the tester, which writes nothing."""
    return env[MODEL_MACHINE_BOOKING_BOOK].get_preview(
        booking.id, machine.id, person.id, fields.Datetime.to_string(start)
    )


def slot_length(preview):
    """How long the slot of a preview runs, as Book Machine reckons the booking on that machine."""
    return fields.Datetime.to_datetime(preview["end"]) - fields.Datetime.to_datetime(preview["start"])


def run_length(env, booking, machine, person, arguments):
    """How long the booking runs on the machine, read from Book Machine's preview of a slot there, so that the end
    the person gave is worked back to a start. None when they gave a start."""
    if not arguments.get("end") or arguments.get("start"):
        return None
    probe = slot_preview(env, booking, machine, person, local_utc(env, arguments["end"], env._("The end")))
    if not probe.get("start"):
        raise OperationRefused(probe.get("message") or env._("The slot could not be checked."))
    return slot_length(probe)


def free_instead(env, preview):
    """Why the slot asked is not free, in the scheduler's words, with the earliest free slot it offers instead for
    the person to choose."""
    if not preview.get("earliest"):
        return env._(
            "%(why)s No free slot was found in the next %(days)s days. Tell the person; nothing was moved.",
            why=preview["message"],
            days=EARLIEST_FREE_HORIZON.days,
        )
    earliest = fields.Datetime.to_datetime(preview["earliest"])
    choice = env._(
        "from %(start)s, ending %(end)s",
        start=spoken_time(env, earliest),
        end=spoken_time(env, earliest + slot_length(preview)),
    )
    return env._(
        "%(why)s Free instead: %(choices)s. Ask the person which they want, as a question with these choices; nothing "
        "was moved.",
        why=preview["message"],
        choices=choice,
    )


def worked_out(env, start, end, by_end, check):
    """What was worked out for the slot, in plain words: the run's length with the start worked out from the end the
    person gave, or the end from their start, and what the scheduler's check found."""
    words = {"length": length_text(env, end - start), "start": spoken_time(env, start), "end": spoken_time(env, end)}
    if by_end:
        detail = env._("%(length)s run, ends %(end)s, so starts %(start)s", **words)
    else:
        detail = env._("%(length)s run, starts %(start)s, so ends %(end)s", **words)
    return [
        {"label": env._("Working out the slot"), "done_label": env._("Worked out the slot"), "detail": detail},
        {"label": env._("Checking the slot"), "done_label": env._("Checked the slot"), "detail": check},
    ]


def book_for_work(env, start, preview, by_end):
    return worked_out(env, start, fields.Datetime.to_datetime(preview["end"]), by_end, preview["message"])


def book_for_summary(env, arguments):
    booking, person, machine, start, preview, by_end = tester_slot(env, arguments)
    summary = fields_summary(
        booking,
        [
            change(env._("Tester"), booking.task_id.assignee_id.name, person.name),
            *slot_changes(env, booking, machine, start, fields.Datetime.to_datetime(preview["end"])),
            change(env._("Slot"), "", preview["message"]),
            arguments.get("reason") and change(env._("Reason"), "", arguments["reason"]),
        ],
    )
    slot = {name: utc_time(preview[name]) for name in ("start", "end", "due")}
    return localized(
        env,
        {
            **summary,
            "slot": {"verdict": preview["verdict"], **slot},
            "work": book_for_work(env, start, preview, by_end),
        },
    )


def booked_for(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    when = spoken_time(env, booking.starts_at)
    if booking.machine_id:
        return env._(
            "%(booking)s is booked for %(person)s on %(machine)s %(when)s.",
            booking=booking.display_name,
            person=booking.person_id.name,
            machine=booking.machine_id.display_name,
            when=when,
        )
    return env._(
        "%(booking)s is booked for %(person)s %(when)s.",
        booking=booking.display_name,
        person=booking.person_id.name,
        when=when,
    )


@assistant_operation(
    "booking.book_for",
    "Book a proposed booking of a department the person plans for a tester authorized for its parameter, on a "
    "machine linked to its method, at the start or the end the person gave, as Book Machine does: the test's task "
    "goes to that tester, with a reason when it moves from another, and the slot is reserved at once. With an end, "
    "MediLab works the start out from the booking's length. It checks the slot first: one that is not free is "
    "refused with why and the free slot to offer instead, and one that ends after the internal due date is refused.",
    {
        "type": "object",
        "properties": {
            "booking_id": BOOKING_ARGUMENT,
            "person_id": {"type": "integer", "description": "The tester's id, from record.find of a person"},
            **PLACE_PROPERTIES,
            "machine_id": {
                "type": "integer",
                "description": "A machine linked to the booking's method, from record.find; the booking's own when "
                "left out",
            },
            "reason": {"type": "string", "description": "Why the test's task moves from the person it is assigned to"},
        },
        "required": ["booking_id", "person_id"],
        "additionalProperties": False,
    },
    lambda env, arguments: TIER_WRITE if tester_slot(env, arguments)[1] == me(env) else TIER_CONFIRM,
    category=CATEGORY,
    summary=book_for_summary,
    label=_lt("Booking a slot for a tester"),
    done_label=_lt("Booked a slot for a tester"),
    records=lambda env, arguments, data: [
        env[MODEL_MACHINE_BOOKING].browse(data["id"]),
        env[MODEL_MACHINE_BOOKING].browse(data["id"]).person_id,
    ],
    confirmation=booked_for,
)
def book_for_tester(env, arguments):
    booking, person, machine, start, preview, by_end = tester_slot(env, arguments)
    env[MODEL_MACHINE_BOOKING_BOOK].create(
        {
            "booking_id": booking.id,
            "person_id": person.id,
            "machine_id": machine.id,
            "starts_at": start,
            "reason": arguments.get("reason"),
        }
    ).action_confirm()
    return {**booking_answer(booking), "work": book_for_work(env, start, preview, by_end)}


BOOKING_ARGUMENTS = {
    "type": "object",
    "properties": {"booking_id": BOOKING_ARGUMENT},
    "required": ["booking_id"],
    "additionalProperties": False,
}


def proposed_slot(env, arguments):
    """The proposed booking with a tester and a slot, which its head approves."""
    booking = planned_booking(env, arguments)
    if booking.status != "proposed" or not booking.person_id or not booking.starts_at:
        raise OperationRefused(
            env._("%s has no proposed slot with a tester to approve; book it for a tester.", booking.display_name)
        )
    if not booking._proposed_slot_is_available():
        raise OperationRefused(
            env._(
                "The slot of %s was taken meanwhile; read the planning queue again for its new slot.",
                booking.display_name,
            )
        )
    return booking


def approve_summary(env, arguments):
    booking = proposed_slot(env, arguments)
    return fields_summary(
        booking,
        [
            change(
                env._("Status"),
                selection_label(booking, "status", booking.status),
                selection_label(booking, "status", "scheduled"),
            ),
            change(env._("Tester"), "", booking.person_id.name),
            booking.machine_id and change(env._("Machine"), "", booking.machine_id.display_name),
            change(env._("Start"), "", spoken_time(env, booking.starts_at)),
            booking.due_date and change(env._("Internal due date"), "", spoken_time(env, booking.due_date)),
        ],
    )


@assistant_operation(
    "booking.approve",
    "Approve a proposed booking that has a tester and a slot, such as a slot a tester asked for, in a department the "
    "person plans: it reserves the tester, the machine and the rooms together and tells the tester. MediLab refuses "
    "a slot taken meanwhile or ending after the internal due date.",
    BOOKING_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=approve_summary,
    label=_lt("Approving a booking"),
    done_label=_lt("Approved a booking"),
    records=the_booking,
    confirmation=lambda env, arguments, data: env._(
        "%(booking)s is approved and reserved, starting %(when)s.",
        booking=env[MODEL_MACHINE_BOOKING].browse(data["id"]).display_name,
        when=spoken_time(env, env[MODEL_MACHINE_BOOKING].browse(data["id"]).starts_at),
    ),
)
def approve_booking(env, arguments):
    booking = proposed_slot(env, arguments)
    booking.action_approve()
    return booking_answer(booking)


def waiting_move(env, arguments):
    """The reserved booking whose tester asks to move it, which only the Lab Head decides."""
    booking = find_readable(env, MODEL_MACHINE_BOOKING, arguments["booking_id"])
    booking._check_decides_move()
    if arguments["decision"] == DECISION_REFUSE and not (arguments.get("reason") or "").strip():
        raise OperationRefused(env._("Ask the person why the move is refused; the tester is told the reason."))
    if arguments["decision"] == DECISION_APPROVE:
        # Refuses a requested slot where the tester, the machine or a room is taken, as approving would.
        booking._check_move_slot(booking.requested_start, booking.requested_machine_id)
    return booking


def move_summary(env, arguments):
    booking = waiting_move(env, arguments)
    approves = arguments["decision"] == DECISION_APPROVE
    summary = fields_summary(
        booking,
        [
            change(env._("Move request"), "", env._("Approve") if approves else env._("Refuse")),
            change(env._("Start"), spoken_time(env, booking.starts_at), spoken_time(env, booking.requested_start)),
            change(env._("Machine"), booking.machine_id.display_name, booking.requested_machine_id.display_name),
            change(env._("Tester's reason"), "", booking.move_reason),
            not approves and change(env._("Reason to refuse"), "", arguments["reason"]),
        ],
    )
    late = approves and booking.move_ends_late
    text = env._("The requested slot ends after the internal due date; the test will be at risk.")
    return with_warnings(summary, [{"text": text, "acknowledge": True}] if late else [])


def move_decided(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    if arguments["decision"] == DECISION_REFUSE:
        return env._("The move of %s was refused; it keeps its slot and its tester is told why.", booking.display_name)
    return env._(
        "%(booking)s was moved to %(when)s, as its tester asked.",
        booking=booking.display_name,
        when=spoken_time(env, booking.starts_at),
    )


@assistant_operation(
    "booking.decide_move",
    "Approve or refuse a tester's request to move their reserved booking, as the Lab Head: approving moves and pins "
    "the booking when its tester, machine and rooms are free in the requested slot; refusing needs a reason and keeps "
    "its slot. The tester is told either way.",
    {
        "type": "object",
        "properties": {
            "booking_id": BOOKING_ARGUMENT,
            "decision": {"type": "string", "enum": [DECISION_APPROVE, DECISION_REFUSE]},
            "reason": {"type": "string", "description": "Why the move is refused"},
        },
        "required": ["booking_id", "decision"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=move_summary,
    label=_lt("Deciding a move request"),
    done_label=_lt("Decided a move request"),
    records=the_booking,
    confirmation=move_decided,
)
def decide_move(env, arguments):
    booking = waiting_move(env, arguments)
    if arguments["decision"] == DECISION_APPROVE:
        booking.action_approve_move()
    else:
        env[MODEL_MACHINE_BOOKING_MOVE_REFUSE].create(
            {"booking_id": booking.id, "reason": arguments["reason"]}
        ).action_refuse()
    return booking_answer(booking)


def pinned_proposal(env, arguments):
    booking = planned_booking(env, arguments)
    booking._check_adjustable()
    if booking.status != "proposed" or not booking.is_pinned:
        raise OperationRefused(env._("%s is not a pinned proposed booking.", booking.display_name))
    return booking


def return_summary(env, arguments):
    booking = pinned_proposal(env, arguments)
    return fields_summary(
        booking,
        [
            change(env._("Pinned"), env._("Yes"), env._("No")),
            change(
                env._("Slot"),
                booking.starts_at and spoken_time(env, booking.starts_at),
                env._("Placed again by the plan"),
            ),
        ],
    )


def returned(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    if not booking.starts_at:
        return env._("%s went back to the plan, which found it no slot.", booking.display_name)
    return env._(
        "%(booking)s went back to the plan, which places it %(when)s.",
        booking=booking.display_name,
        when=spoken_time(env, booking.starts_at),
    )


@assistant_operation(
    "booking.return_to_plan",
    "Return a pinned proposed booking of a department the person plans to the plan, which places it again by its "
    "own rule.",
    BOOKING_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=return_summary,
    label=_lt("Returning a booking to the plan"),
    done_label=_lt("Returned a booking to the plan"),
    records=the_booking,
    confirmation=returned,
)
def return_to_plan(env, arguments):
    booking = pinned_proposal(env, arguments)
    booking.action_return_to_plan()
    return booking_answer(booking)


def push_back(env, arguments):
    """The urgent booking, the values of its Push Back the Day dialog and the plan the dialog works out: each booking
    of the machine's day with its new slot. What stands in the way is refused as the dialog lists it."""
    booking = planned_booking(env, arguments)
    if booking.priority != "urgent":
        raise OperationRefused(env._("%s is not urgent; only urgent work pushes back a day.", booking.display_name))
    dialogs = env[MODEL_MACHINE_BOOKING_PUSH].with_context(default_booking_id=booking.id)
    values = {
        "booking_id": booking.id,
        "machine_id": arguments.get("machine_id")
        or dialogs.default_get(["booking_id", "machine_id"]).get("machine_id"),
    }
    length = None
    if arguments.get("end") and not arguments.get("start"):
        probe = dialogs.new(values)
        length = probe._urgent_length(booking, probe.machine_id)
    start, end = asked_start(env, booking, length, arguments)
    if start:
        values["starts_at"] = start
    if "shift_minutes" in arguments:
        values["shift_minutes"] = arguments["shift_minutes"]
    dialog = dialogs.new(values)
    if not dialog.machine_id or dialog.machine_id not in dialog.available_machine_ids._origin:
        raise OperationRefused(
            env._(
                "Choose a machine linked to the method of %(booking)s: %(machines)s.",
                booking=booking.display_name,
                machines=", ".join(dialog.available_machine_ids.mapped("display_name")) or env._("none is linked"),
            )
        )
    plan = dialog._push_plan()
    if plan.problems:
        raise OperationRefused("\n".join(plan.problems))
    return booking, dialog, values, plan, bool(end)


def push_summary(env, arguments):
    booking, dialog, _values, plan, by_end = push_back(env, arguments)
    moves = [
        {
            "record": {"model": MODEL_MACHINE_BOOKING, "id": moved.id, "name": moved.display_name},
            "machine": dialog.machine_id.display_name,
            "from": slot(moved.starts_at, moved.ends_at),
            "to": slot(start, end),
            "state": "safe",
        }
        for moved, start, end in plan.moves
    ]
    return schedule_card(
        env,
        booking,
        [
            change(env._("Machine"), "", dialog.machine_id.display_name),
            change(env._("Urgent test starts"), "", spoken_time(env, dialog.starts_at)),
            change(env._("End"), "", spoken_time(env, dialog.starts_at + plan.length)),
            change(env._("Length"), "", length_text(env, plan.length)),
            change(env._("Push back"), "", env._("%s minutes", dialog.shift_minutes)),
            change(env._("Bookings that move"), "", str(len(moves))),
        ],
        moves,
        {"shifted": len(moves), "held_back": 0, "conflicts": 0, "at_risk": 0},
    ) | {"work": push_work(env, dialog, plan, by_end)}


def push_work(env, dialog, plan, by_end):
    """What was worked out for the urgent test's slot and the day behind it."""
    check = env._("%s bookings move later; each still ends by its due date.", len(plan.moves))
    return worked_out(env, dialog.starts_at, dialog.starts_at + plan.length, by_end, check)


def pushed_back(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    if booking.status == "scheduled":
        return env._(
            "%(booking)s is fitted in %(when)s, and the rest of the machine's day moved later.",
            booking=booking.display_name,
            when=spoken_time(env, booking.starts_at),
        )
    return env._(
        "The push-back for %s waits for the heads of the other departments whose bookings move.", booking.display_name
    )


@assistant_operation(
    "booking.push_back",
    "Fit an urgent proposed booking that has a tester in on a machine by pushing back the rest of that machine's "
    "day, as Push Back the Day does: every scheduled booking there that has not started moves later by the minutes "
    "given, by default just enough. The urgent test is placed at the start or the end the person gave; with an "
    "end, MediLab works the start out from its length, and it works out the start and the minutes when left out. It "
    "refuses, naming it, anything that does not fit. The moves of other departments wait for their heads.",
    {
        "type": "object",
        "properties": {
            "booking_id": BOOKING_ARGUMENT,
            "machine_id": {"type": "integer", "description": "The machine whose day is pushed back, from record.find"},
            **PLACE_PROPERTIES,
            "shift_minutes": {"type": "integer", "minimum": 0, "description": "How many minutes the day moves later"},
        },
        "required": ["booking_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=push_summary,
    label=_lt("Pushing back a machine's day"),
    done_label=_lt("Pushed back a machine's day"),
    records=the_booking,
    confirmation=pushed_back,
)
def push_back_day(env, arguments):
    booking, dialog, values, plan, by_end = push_back(env, arguments)
    work = push_work(env, dialog, plan, by_end)
    env[MODEL_MACHINE_BOOKING_PUSH].create(values).action_request()
    return {**booking_answer(booking), "work": work}


def revision_to_decide(env, arguments):
    """The proposed plan revision, which the person approves when a move of their departments waits, or rejects."""
    revision = find_readable(env, MODEL_PLAN_REVISION, arguments["revision_id"])
    if revision.status != "proposed":
        raise OperationRefused(env._("Only a proposed plan revision is approved or rejected."))
    if arguments["decision"] == DECISION_APPROVE and not revision.can_approve:
        raise OperationRefused(env._("No move of this plan revision waits for your approval."))
    if not revision.can_decide:
        raise OperationRefused(env._("Only the head of a department this plan revision moves decides it."))
    return revision


def revision_summary(env, arguments):
    revision = revision_to_decide(env, arguments)
    shown = read_revision(env, {"revision_id": revision.id})
    approves = arguments["decision"] == DECISION_APPROVE
    counts = shown["counts"]
    moves = [
        {
            "record": {
                "model": MODEL_MACHINE_BOOKING,
                "id": row["booking_id"],
                "name": f"{row['code']}: {row['parameter']}",
            },
            "machine": row["to_machine"] or row["from_machine"],
            "from": {"start": row["old_start"], "end": row["old_end"]},
            "to": {"start": row["new_start"], "end": row["new_end"]},
            "state": MOVE_STATES[row["consequence"]],
        }
        for row in shown["moves"]["rows"]
    ]
    warnings = [
        counts["held_back"]
        and env._(
            "%s moves are held back until the customer agrees to a later date; their bookings keep their slots.",
            counts["held_back"],
        ),
        counts["conflicts"]
        and env._("%s moves would move a pinned booking, which no revision moves.", counts["conflicts"]),
    ]
    card = schedule_card(
        env,
        revision,
        [
            change(
                env._("Plan revision"),
                "",
                env._("Approve the moves of your departments") if approves else env._("Reject: every booking stays"),
            ),
            change(env._("For"), "", shown["kind_label"]),
            change(env._("Reason"), "", shown["reason"]),
            change(env._("Moves"), "", str(shown["moves"]["count"])),
        ],
        moves,
        counts,
        warnings,
    )
    return {**card, "moves_count": shown["moves"]["count"]}


def revision_decided(env, arguments, data):
    revision = env[MODEL_PLAN_REVISION].browse(data["id"])
    department = revision.department_id.name
    if data["replaced"]:
        return env._(
            "The plan of %s changed since this revision was proposed; it was worked out again and nothing was "
            "approved.",
            department,
        )
    if arguments["decision"] == DECISION_REJECT:
        return env._("The plan revision of %s was rejected; every booking keeps its slot.", department)
    if revision.status == "applied":
        return env._("The plan revision of %s was applied; its bookings moved and their testers are told.", department)
    return env._("Your moves of the plan revision of %s are approved; it waits for the other heads.", department)


@assistant_operation(
    "plan_revision.decide",
    "Approve the moves of the person's departments in a proposed plan revision, or reject the revision. The revision "
    "is applied once every move to approve is approved; MediLab checks the plan again first and, when it changed, "
    "works the revision out again and approves nothing. Read it with plan_revision.read first.",
    {
        "type": "object",
        "properties": {
            "revision_id": {"type": "integer", "description": "The plan revision's id, from plan_revision.list"},
            "decision": {"type": "string", "enum": [DECISION_APPROVE, DECISION_REJECT]},
        },
        "required": ["revision_id", "decision"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=revision_summary,
    label=_lt("Deciding a plan revision"),
    done_label=_lt("Decided a plan revision"),
    records=lambda env, arguments, data: [env[MODEL_PLAN_REVISION].browse(data["id"])],
    confirmation=revision_decided,
)
def decide_revision(env, arguments):
    revision = revision_to_decide(env, arguments)
    if arguments["decision"] == DECISION_APPROVE:
        # Approving answers a notice when the plan changed and the revision was worked out again.
        replaced = isinstance(revision.action_approve(), dict)
    else:
        revision.action_reject()
        replaced = False
    return {
        "id": revision.id,
        "status": selection_label(revision, "status", revision.status),
        "replaced": replaced,
    }


def suggestions(env, arguments):
    """The department and its unassigned tests the plan holds a tester for, as the board's preview lists them."""
    plan = plan_of(env, arguments)
    wanted = arguments.get("sample_test_ids")
    rows = [
        row
        for row in plan["queue"]
        if not row["tester_id"] and row["suggested_tester_id"] and (not wanted or row["id"] in wanted)
    ]
    if not rows:
        raise OperationRefused(
            env._("No unassigned test of %s has a suggested tester now.", plan["department"]["name"])
        )
    return plan["department"], rows


def suggested_summary(env, arguments):
    department, rows = suggestions(env, arguments)
    items = [
        {
            "id": row["id"],
            "code": row["code"],
            "parameter": row["parameter"],
            "tester": row["suggested_tester"],
            "machine": row["machine"],
            "start": utc_time(row["start"]),
            "end": utc_time(row["end"]),
            "due": utc_time(row["due"]),
        }
        for row in rows
    ]
    return localized(
        env,
        {
            "kind": SUMMARY_LIST,
            "document": None,
            "changes": [
                change(env._("Department"), "", department["name"]),
                change(env._("Tests to assign"), "", str(len(items))),
            ],
            "items": items[:LIST_LIMIT],
            "items_count": len(items),
        },
    )


@assistant_operation(
    "planning.assign_suggested",
    "Assign the unassigned tests of a department the person plans to the testers the plan holds for them, all of "
    "them or only the tests named, as Assign Suggested does. A test whose suggestion changed or that got a tester "
    "meanwhile is skipped with why; each assignment reserves its slot when it is free.",
    {
        "type": "object",
        "properties": {
            "department_id": DEPARTMENT_ARGUMENT,
            "sample_test_ids": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "Only these tests, by the ids planning.queue gave; every suggested one when left out",
            },
        },
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=suggested_summary,
    label=_lt("Assigning the suggested testers"),
    done_label=_lt("Assigned the suggested testers"),
    records=lambda env, arguments, data: [env[MODEL_SAMPLE_TEST].browse(data["test_ids"])],
    confirmation=lambda env, arguments, data: env._(
        "%(assigned)s tests were assigned to their suggested testers; %(skipped)s were skipped.",
        assigned=len(data["assigned"]),
        skipped=len(data["skipped"]),
    ),
)
def assign_suggested(env, arguments):
    department, rows = suggestions(env, arguments)
    result = env[MODEL_PLANNING_BOARD].action_assign_suggested(
        department["id"], {str(row["id"]): row["suggested_tester_id"] for row in rows}
    )
    return localized(
        env,
        {
            "department": department,
            "test_ids": [row["id"] for row in rows],
            "assigned": [{**row, "start": utc_time(row["start"])} for row in result["assigned"]],
            "skipped": result["skipped"],
        },
    )
