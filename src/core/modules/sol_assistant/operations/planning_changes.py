"""The assistant's changes to a department's plan, each made by the method the planning board's button or dialog
calls, as the person: booking a slot for a tester, approving a booking or a move, returning a booking to the plan,
pushing back a machine's day, deciding a plan revision and assigning the suggested testers. Every slot and every
refusal is the scheduler's."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.bookings import booking_answer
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
    person = wizard.authorized_person_ids.filtered(lambda item: item.id == arguments["person_id"])
    if not person:
        raise OperationRefused(
            env._(
                "That person is not authorized to test %(booking)s in its department; it can go to %(people)s.",
                booking=booking.display_name,
                people=", ".join(wizard.authorized_person_ids.mapped("name")) or env._("nobody yet"),
            )
        )
    machine = booking.machine_id
    if arguments.get("machine_id"):
        machine = env[MODEL_MACHINE].browse(arguments["machine_id"])
        if machine not in wizard.available_machine_ids:
            raise OperationRefused(
                env._(
                    "That machine is not linked to the method of %(booking)s; its machines are %(machines)s.",
                    booking=booking.display_name,
                    machines=", ".join(wizard.available_machine_ids.mapped("display_name")),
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
    start = local_utc(env, arguments["start"], env._("The start"))
    preview = env[MODEL_MACHINE_BOOKING_BOOK].get_preview(
        booking.id, machine.id, person.id, fields.Datetime.to_string(start)
    )
    verdict = preview["verdict"]
    if verdict == VERDICT_CONFLICT and preview.get("earliest"):
        raise OperationRefused(
            env._(
                "%(why)s The earliest free start there is %(when)s.",
                why=preview["message"],
                when=spoken_time(env, fields.Datetime.to_datetime(preview["earliest"])),
            )
        )
    if verdict == VERDICT_CONFLICT:
        raise OperationRefused(
            env._(
                "%(why)s No free start was found there in the next %(days)s days.",
                why=preview["message"],
                days=EARLIEST_FREE_HORIZON.days,
            )
        )
    if verdict == VERDICT_LATE:
        raise OperationRefused(
            env._("%s Change the test's internal due date first, or choose an earlier start.", preview["message"])
        )
    if verdict not in (VERDICT_FREE, VERDICT_JOINS):
        raise OperationRefused(preview.get("message") or env._("The slot could not be checked."))
    return booking, person, machine, start, preview


def book_for_summary(env, arguments):
    booking, person, machine, start, preview = tester_slot(env, arguments)
    summary = fields_summary(
        booking,
        [
            change(env._("Tester"), booking.task_id.assignee_id.name, person.name),
            machine and change(env._("Machine"), booking.machine_id.display_name, machine.display_name),
            change(env._("Start"), booking.starts_at and spoken_time(env, booking.starts_at), spoken_time(env, start)),
            change(env._("Slot"), "", preview["message"]),
            arguments.get("reason") and change(env._("Reason"), "", arguments["reason"]),
        ],
    )
    slot = {name: utc_time(preview[name]) for name in ("start", "end", "due")}
    return localized(env, {**summary, "slot": {"verdict": preview["verdict"], **slot}})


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
    "machine linked to its method and at a start, as Book Machine does: the test's task goes to that tester, with a "
    "reason when it moves from another, and the slot is reserved at once. MediLab checks the slot first: one that is "
    "not free, or ends after the internal due date, is refused with why and the earliest free start.",
    {
        "type": "object",
        "properties": {
            "booking_id": BOOKING_ARGUMENT,
            "person_id": {"type": "integer", "description": "The tester's id, from record.find of a person"},
            "start": {"type": "string", "description": "YYYY-MM-DD HH:MM in the person's time zone"},
            "machine_id": {
                "type": "integer",
                "description": "A machine linked to the booking's method, from record.find; the booking's own when "
                "left out",
            },
            "reason": {"type": "string", "description": "Why the test's task moves from the person it is assigned to"},
        },
        "required": ["booking_id", "person_id", "start"],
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
    booking, person, machine, start, _preview = tester_slot(env, arguments)
    env[MODEL_MACHINE_BOOKING_BOOK].create(
        {
            "booking_id": booking.id,
            "person_id": person.id,
            "machine_id": machine.id,
            "starts_at": start,
            "reason": arguments.get("reason"),
        }
    ).action_confirm()
    return booking_answer(booking)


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
    if "start" in arguments:
        values["starts_at"] = local_utc(env, arguments["start"], env._("The start"))
    if "shift_minutes" in arguments:
        values["shift_minutes"] = arguments["shift_minutes"]
    dialog = dialogs.new(values)
    if not dialog.machine_id or dialog.machine_id not in dialog.available_machine_ids:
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
    return booking, dialog, values, plan


def push_summary(env, arguments):
    booking, dialog, _values, plan = push_back(env, arguments)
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
            change(env._("Push back"), "", env._("%s minutes", dialog.shift_minutes)),
            change(env._("Bookings that move"), "", str(len(moves))),
        ],
        moves,
        {"shifted": len(moves), "held_back": 0, "conflicts": 0, "at_risk": 0},
    )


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
    "given, by default just enough. MediLab works out the start and the minutes when left out and refuses, naming "
    "it, anything that does not fit. The moves of other departments wait for their heads.",
    {
        "type": "object",
        "properties": {
            "booking_id": BOOKING_ARGUMENT,
            "machine_id": {"type": "integer", "description": "The machine whose day is pushed back, from record.find"},
            "start": {"type": "string", "description": "When the urgent test starts, YYYY-MM-DD HH:MM"},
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
    booking, _dialog, values, _plan = push_back(env, arguments)
    env[MODEL_MACHINE_BOOKING_PUSH].create(values).action_request()
    return booking_answer(booking)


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
