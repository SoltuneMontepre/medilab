"""The head's review of a measurement past its end, as the booking form's buttons make it: accepting the end its tester
reported, setting another through the Set Estimate dialog, or marking the end unknown. The plan is recalculated by
MediLab."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.bookings import booking_answer
from odoo.addons.sol_assistant.operations.planning_changes import BOOKING_ARGUMENT, CATEGORY, planned_booking
from odoo.addons.sol_assistant.operations.sample_tests import local_utc
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    *(
        (MODEL_MACHINE_BOOKING, name)
        for name in (
            "action_accept_overrun_estimate",
            "action_mark_overrun_unknown",
            "can_review_overrun",
            "status",
            "overrun_state",
            "estimated_end",
            "overrun_note",
        )
    ),
    *(
        (MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE, name)
        for name in ("action_confirm", "booking_id", "estimated_end", "cannot_estimate", "note")
    ),
]

DECISION_ACCEPT = "accept"
DECISION_SET = "set"
DECISION_UNKNOWN = "unknown"


def overrun_to_review(env, arguments):
    """The measurement past its end of a department the person plans, the decision and the end it gives. Accepting
    needs an end the tester reported; setting another needs the end the person gave."""
    booking = planned_booking(env, arguments)
    if not booking.can_review_overrun:
        raise OperationRefused(
            env._("%s is not a measurement past its end that you review.", booking.display_name)
            if booking.status == "in_progress"
            else env._("%s is not being measured; only a measurement past its end is reviewed.", booking.display_name)
        )
    decision = arguments["decision"]
    if decision == DECISION_ACCEPT:
        if booking.overrun_state != "awaiting_review" or not booking.estimated_end:
            raise OperationRefused(
                env._(
                    "%s has no end reported by its tester to accept; set an end, or mark it unknown.",
                    booking.display_name,
                )
            )
        return booking, decision, booking.estimated_end
    if decision == DECISION_SET:
        if not arguments.get("estimated_end"):
            raise OperationRefused(env._("Ask the person until when the machine is held."))
        return booking, decision, local_utc(env, arguments["estimated_end"], env._("The estimated end"))
    return booking, decision, None


def review_summary(env, arguments):
    booking, _decision, end = overrun_to_review(env, arguments)
    return fields_summary(
        booking,
        [
            change(
                env._("Overrun"),
                selection_label(booking, "overrun_state", booking.overrun_state),
                selection_label(booking, "overrun_state", "extended" if end else "unknown"),
            ),
            change(
                env._("Machine held until"),
                booking.estimated_end and spoken_time(env, booking.estimated_end),
                spoken_time(env, end) if end else env._("The measurement is finished"),
            ),
            arguments.get("note") and change(env._("Note"), booking.overrun_note or "", arguments["note"]),
        ],
    )


def reviewed(env, arguments, data):
    booking = env[MODEL_MACHINE_BOOKING].browse(data["id"])
    if not booking.estimated_end:
        return env._(
            "%s holds its machine until the measurement is finished; the plan was recalculated.", booking.display_name
        )
    return env._(
        "%(booking)s holds its machine until %(when)s; the plan was recalculated.",
        booking=booking.display_name,
        when=spoken_time(env, booking.estimated_end),
    )


@assistant_operation(
    "booking.review_overrun",
    "Review a tester's measurement past its end, of a department the person plans, as its head or the Lab Head: "
    "accept the end the tester reported, set another end the person gave, or mark the end unknown, which holds the "
    "machine until the measurement is finished. The plan is recalculated.",
    {
        "type": "object",
        "properties": {
            "booking_id": BOOKING_ARGUMENT,
            "decision": {"type": "string", "enum": [DECISION_ACCEPT, DECISION_SET, DECISION_UNKNOWN]},
            "estimated_end": {
                "type": "string",
                "description": "Until when the machine is held, YYYY-MM-DD HH:MM in the person's time zone, for set",
            },
            "note": {"type": "string", "description": "What the head found, as the person wrote it"},
        },
        "required": ["booking_id", "decision"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=review_summary,
    label=_lt("Reviewing an overrun"),
    done_label=_lt("Reviewed an overrun"),
    records=lambda env, arguments, data: [env[MODEL_MACHINE_BOOKING].browse(data["id"])],
    confirmation=reviewed,
    category=CATEGORY,
)
def review_overrun(env, arguments):
    booking, decision, end = overrun_to_review(env, arguments)
    if decision == DECISION_ACCEPT and not arguments.get("note"):
        booking.action_accept_overrun_estimate()
    elif decision == DECISION_UNKNOWN and not arguments.get("note"):
        booking.action_mark_overrun_unknown()
    else:
        env[MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE].create(
            {
                "booking_id": booking.id,
                "estimated_end": end or False,
                "cannot_estimate": not end,
                "note": arguments.get("note") or booking.overrun_note,
            }
        ).action_confirm()
    return booking_answer(booking)
