"""The Head of Laboratory's decision of a priority review, made by the Approve and Refuse buttons of the review's form.
Each is confirmed first, on a card that shows the review's changes. Approving runs the laboratory's simulation again:
when the schedule changed since the review was asked for, nothing is approved and the review shows the new changes."""

from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import LIST_LIMIT, TIER_CONFIRM
from odoo.addons.sol_assistant.operations.priority import (
    MODEL_PRIORITY_REVIEW,
    MODEL_PRIORITY_REVIEW_MOVE,
    review_values,
    reviews_open,
)
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation, find_readable
from odoo.addons.sol_assistant.services.summaries import (
    LINE_ADDED,
    LINE_CHANGED,
    change,
    fields_summary,
    line,
    selection_label,
    warning,
)
from odoo.addons.sol_assistant.services.times import localized

_lt = LazyTranslate(__name__)

# The methods and fields of the models this file calls, which the assistant's self-check finds on the models.
USES = [
    (MODEL_PRIORITY_REVIEW, "status"),
    (MODEL_PRIORITY_REVIEW, "can_decide"),
    (MODEL_PRIORITY_REVIEW, "at_risk_count"),
    (MODEL_PRIORITY_REVIEW, "move_ids"),
    (MODEL_PRIORITY_REVIEW, "decision_note"),
    (MODEL_PRIORITY_REVIEW, "action_approve"),
    (MODEL_PRIORITY_REVIEW, "action_refuse"),
    (MODEL_PRIORITY_REVIEW_MOVE, "kind"),
    (MODEL_PRIORITY_REVIEW_MOVE, "label"),
    (MODEL_PRIORITY_REVIEW_MOVE, "machine_id"),
    (MODEL_PRIORITY_REVIEW_MOVE, "starts_at"),
    (MODEL_PRIORITY_REVIEW_MOVE, "previous_machine_id"),
    (MODEL_PRIORITY_REVIEW_MOVE, "previous_starts_at"),
    (MODEL_PRIORITY_REVIEW_MOVE, "due_date"),
]

# The statuses of a review the Head of Laboratory decides.
PENDING = "pending"
APPROVED = "approved"
REFUSED = "refused"
# The change of a review that places one of the order's own tests rather than moving other work.
INCOMING = "incoming"

REVIEW_ARGUMENTS = {
    "type": "object",
    "properties": {
        "review_id": {"type": "integer", "description": "The priority review's id, from priority_review.list"}
    },
    "required": ["review_id"],
    "additionalProperties": False,
}


def decides_reviews(env):
    """Whether the person approves and refuses priority reviews, as the form's buttons allow."""
    return reviews_open(env) and env[MODEL_PRIORITY_REVIEW]._has_permission("edit")


def review_of(env, arguments):
    return find_readable(env, MODEL_PRIORITY_REVIEW, arguments["review_id"])


def to_decide(env, arguments):
    """The review the person decides, refused as the form hides its buttons."""
    review = review_of(env, arguments)
    review.check_access("write")
    if not review.can_decide:
        raise OperationRefused(
            env._("The priority review of order %s does not wait for your decision.", review.order_name)
        )
    return review


def slot(env, machine, start):
    """Where and when a test of the review runs, as its form shows it."""
    if not start:
        return machine.display_name or ""
    return env._("%(machine)s, %(start)s", machine=machine.display_name or "", start=spoken_time(env, start))


def change_lines(env, review):
    """The review's changes as the card's lines: each test of the order placed, and each other test moved."""
    lines = []
    for move in review.move_ids[:LIST_LIMIT]:
        kind = selection_label(move, "kind", move.kind)
        if move.kind == INCOMING:
            lines.append(line(LINE_ADDED, move.label, [change(kind, "", slot(env, move.machine_id, move.starts_at))]))
            continue
        changes = [
            change(
                kind,
                slot(env, move.previous_machine_id, move.previous_starts_at),
                slot(env, move.machine_id, move.starts_at),
            )
        ]
        if move.due_date:
            changes.append(change(env._("Internal due date"), "", spoken_time(env, move.due_date)))
        lines.append(line(LINE_CHANGED, move.label, changes))
    return lines


def decision_summary(env, review, after, extra=()):
    warnings = []
    if review.at_risk_count:
        warnings.append(
            warning(env._("%s other tests move past their internal due date.", review.at_risk_count), acknowledge=True)
        )
    if len(review.move_ids) > LIST_LIMIT:
        warnings.append(warning(env._("The card shows the first %s changes of the review.", LIST_LIMIT)))
    return fields_summary(
        review,
        [
            change(
                env._("Status"),
                selection_label(review, "status", review.status),
                selection_label(review, "status", after),
            ),
            change(env._("Impact"), "", selection_label(review, "impact", review.impact)),
            *extra,
        ],
        lines=change_lines(env, review),
        warnings=warnings,
    )


def decided(env, arguments):
    return env[MODEL_PRIORITY_REVIEW].browse(arguments["review_id"])


def approved(env, arguments, data):
    review = decided(env, arguments)
    if review.status == APPROVED:
        return env._(
            "The priority review of order %s is approved; Sales accepts or declines the priority request.",
            review.order_name,
        )
    return env._(
        "Nothing was approved: the schedule changed since the review of order %s was asked for. Check its new changes.",
        review.order_name,
    )


@assistant_operation(
    "priority_review.approve",
    "Approve a priority review that waits for the person, as its Approve button does, after reading it with "
    "priority_review.read; Sales then accepts or declines the priority request. The laboratory's simulation runs "
    "again first: when the schedule changed since the review was asked for, nothing is approved and the review shows "
    "the new changes to read again.",
    REVIEW_ARGUMENTS,
    TIER_CONFIRM,
    summary=lambda env, arguments: decision_summary(env, to_decide(env, arguments), APPROVED),
    category="priority-orders",
    label=_lt("Approving a priority review"),
    done_label=_lt("Decided a priority review"),
    available=decides_reviews,
    records=lambda env, arguments, data: [decided(env, arguments)],
    confirmation=approved,
)
def approve_review(env, arguments):
    review = to_decide(env, arguments)
    review.action_approve()
    return localized(env, {**review_values(review), "schedule_changed": review.status == PENDING})


def note_of(env, arguments):
    note = (arguments["note"] or "").strip()
    if not note:
        raise OperationRefused(env._("Ask the person what to tell Sales; never write the note."))
    return note


@assistant_operation(
    "priority_review.refuse",
    "Refuse a priority review that waits for the person, as its Refuse button does, with the note to Sales saying why "
    "the date is refused. The note is the person's words: ask for it, never write it.",
    {
        "type": "object",
        "properties": {
            "review_id": {"type": "integer", "description": "The priority review's id, from priority_review.list"},
            "note": {"type": "string", "description": "The note to Sales, as the person gave it"},
        },
        "required": ["review_id", "note"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    summary=lambda env, arguments: decision_summary(
        env,
        to_decide(env, arguments),
        REFUSED,
        [change(env._("Note to Sales"), to_decide(env, arguments).decision_note or "", note_of(env, arguments))],
    ),
    category="priority-orders",
    label=_lt("Refusing a priority review"),
    done_label=_lt("Refused a priority review"),
    available=decides_reviews,
    records=lambda env, arguments, data: [decided(env, arguments)],
    confirmation=lambda env, arguments, data: env._(
        "The priority review of order %s is refused; Sales has your note.", decided(env, arguments).order_name
    ),
)
def refuse_review(env, arguments):
    review = to_decide(env, arguments)
    review.write({"decision_note": note_of(env, arguments)})
    review.action_refuse()
    return localized(env, review_values(review))
