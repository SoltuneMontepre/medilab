"""The assistant's changes to a subcontract dispatch, each through the dispatch form's write or the method its button
or dialog calls: completing a draft, sending it, its carrier taking it, marking it received, cancelling it and
recording a failed delivery. A carrier, a delivery service, a tracking number, a date and a reason are the
person's, never filled in for them."""

from datetime import date

from odoo import fields
from odoo.fields import Command
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM
from odoo.addons.sol_assistant.operations.dispatches import (
    CATEGORY,
    DISPATCH_ARGUMENT,
    dispatch_detail,
    dispatch_of,
    the_dispatch,
)
from odoo.addons.sol_assistant.operations.samples import visible
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.parts.summaries import with_warnings
from odoo.addons.sol_assistant.services.summaries import change, fields_summary, selection_label
from odoo.addons.sol_assistant.services.times import localized
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.services.laboratory_api import api_date

_lt = LazyTranslate(__name__)

# The model methods and fields the handlers rely on, which the assistant's self-check looks for.
USES = [
    *(
        (MODEL_SUBCONTRACT_DISPATCH, name)
        for name in (
            "action_send",
            "action_receive",
            "action_cancel",
            "_hand_over",
            "_report_failed_delivery",
            "_send_refusal",
            "_turnaround_date",
            "courier_choice_ids",
            "carried_by_me",
            "can_report_failure",
        )
    ),
]

DISPATCH_ARGUMENTS = {
    "type": "object",
    "properties": {"dispatch_id": DISPATCH_ARGUMENT},
    "required": ["dispatch_id"],
    "additionalProperties": False,
}


def editable(env, arguments):
    """The dispatch named, for a person who edits dispatches; another is refused as without the permission."""
    dispatch = dispatch_of(env, arguments)
    dispatch._check_permission("edit")
    return dispatch


def in_status(env, dispatch, statuses):
    """Refuse a dispatch that is not in one of the statuses the change needs."""
    if dispatch.status not in statuses:
        raise OperationRefused(
            env._(
                "%(dispatch)s is %(status)s, so this cannot be done with it.",
                dispatch=dispatch.code,
                status=selection_label(dispatch, "status", dispatch.status),
            )
        )


def day_of(env, text, what):
    """A day written as YYYY-MM-DD."""
    try:
        return date.fromisoformat(text)
    except ValueError as error:
        raise OperationRefused(env._("%s must be written as YYYY-MM-DD.", what)) from error


def status_change(env, dispatch, status):
    return change(
        env._("Status"),
        selection_label(dispatch, "status", dispatch.status),
        selection_label(dispatch, "status", status),
    )


def answer(env, dispatch):
    return localized(env, {**dispatch_detail(dispatch), "next": waiting_on(env, dispatch)})


def waiting_on(env, dispatch):
    """Whom the dispatch waits for now, read from its status: a sent one waits for its subcontractor to confirm the
    samples' receipt; any other waits for nobody."""
    if dispatch.status != "sent":
        return []
    return [
        {
            "label": env._("Receipt of the samples to confirm"),
            "who": dispatch.subcontractor_id.display_name or "",
            "record": {"model": dispatch._name, "id": dispatch.id, "name": dispatch.code or ""},
        }
    ]


def draft_values(env, arguments):
    """The draft dispatch and the values the change writes on it, as its form writes them: the sample delivery staff
    among those who hold the role, the delivery service and its tracking number, the dates, and the outsourced tests
    of its subcontractor that no dispatch holds, added or taken out."""
    dispatch = editable(env, arguments)
    in_status(env, dispatch, ("draft",))
    values = {}
    if "courier_id" in arguments:
        courier = dispatch.courier_choice_ids.filtered(lambda person: person.id == arguments["courier_id"])
        if not courier:
            raise OperationRefused(
                env._(
                    "Only sample delivery staff take a dispatch: %s.",
                    ", ".join(dispatch.courier_choice_ids.mapped("name")) or env._("nobody holds that role yet"),
                )
            )
        values["courier_id"] = courier.id
    for name in ("delivery_service", "tracking_number"):
        if name in arguments:
            values[name] = arguments[name].strip() or False
    if "sent_date" in arguments:
        values["sent_date"] = day_of(env, arguments["sent_date"], env._("The date sent"))
    if "expected_date" in arguments:
        values["expected_date"] = day_of(env, arguments["expected_date"], env._("The expected date"))
    added = env[MODEL_SAMPLE_TEST].search([("id", "in", arguments.get("add_sample_test_ids", []))])
    removed = dispatch.sample_test_ids.filtered(lambda test: test.id in arguments.get("remove_sample_test_ids", []))
    for test in added:
        if (
            test.status != "outsourced"
            or test.subcontractor_id != dispatch.subcontractor_id
            or not test.can_move_subcontractor
        ):
            raise OperationRefused(
                env._(
                    "%(test)s is not an outsourced test of %(subcontractor)s that no dispatch holds.",
                    test=test.display_name,
                    subcontractor=dispatch.subcontractor_id.display_name,
                )
            )
    if added or removed:
        values["sample_test_ids"] = [Command.link(test.id) for test in added] + [
            Command.unlink(test.id) for test in removed
        ]
    if not values:
        raise OperationRefused(
            env._("Say what to change on %s: its carrier, its delivery service, its dates or its tests.", dispatch.code)
        )
    return dispatch, values, added, removed


def update_summary(env, arguments):
    dispatch, values, added, removed = draft_values(env, arguments)
    return fields_summary(
        dispatch,
        [
            "courier_id" in values
            and change(
                env._("Sample delivery staff"),
                visible(lambda: dispatch.courier_id.name),
                dispatch.courier_choice_ids.filtered(lambda person: person.id == values["courier_id"]).name,
            ),
            "delivery_service" in values
            and change(
                env._("Delivery service"), dispatch.delivery_service, values["delivery_service"] or env._("None")
            ),
            "tracking_number" in values
            and change(env._("Tracking number"), dispatch.tracking_number, values["tracking_number"] or env._("None")),
            "sent_date" in values
            and change(env._("Date sent"), api_date(dispatch.sent_date), api_date(values["sent_date"])),
            "expected_date" in values
            and change(env._("Expected back"), api_date(dispatch.expected_date), api_date(values["expected_date"])),
            added and change(env._("Tests added"), "", ", ".join(added.mapped("display_name"))),
            removed and change(env._("Tests taken out"), ", ".join(removed.mapped("display_name")), env._("None")),
        ],
    )


@assistant_operation(
    "subcontract_dispatch.update",
    "Complete a draft subcontract dispatch: the sample delivery staff who take it, among those holding that role, "
    "or the delivery service with its tracking number, the date sent, the date the results are expected back, and "
    "the outsourced tests of its subcontractor to add or take out. Only what the person gave is changed.",
    {
        "type": "object",
        "properties": {
            "dispatch_id": DISPATCH_ARGUMENT,
            "courier_id": {"type": "integer", "description": "The sample delivery staff's id, from record.find"},
            "delivery_service": {"type": "string", "description": "The delivery service that carries the samples"},
            "tracking_number": {"type": "string"},
            "sent_date": {"type": "string", "description": "YYYY-MM-DD"},
            "expected_date": {"type": "string", "description": "YYYY-MM-DD, when the results are expected back"},
            "add_sample_test_ids": {"type": "array", "items": {"type": "integer"}},
            "remove_sample_test_ids": {"type": "array", "items": {"type": "integer"}},
        },
        "required": ["dispatch_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=update_summary,
    label=_lt("Completing a subcontract dispatch"),
    done_label=_lt("Completed a subcontract dispatch"),
    records=the_dispatch,
    confirmation=lambda env, arguments, data: (
        env._(
            "%(dispatch)s was changed; it cannot be sent yet: %(why)s",
            dispatch=data["code"],
            why=data["cannot_be_sent_yet"],
        )
        if data["cannot_be_sent_yet"]
        else env._("%s was changed and can be sent now.", data["code"])
    ),
)
def update_dispatch(env, arguments):
    dispatch, values, _added, _removed = draft_values(env, arguments)
    dispatch.write(values)
    return answer(env, dispatch)


def sendable(env, arguments):
    """The draft dispatch the person sends, refused with what still stops it, as the dispatch says it."""
    dispatch = editable(env, arguments)
    in_status(env, dispatch, ("draft",))
    if dispatch.send_refusal:
        raise OperationRefused(dispatch.send_refusal)
    return dispatch


def send_summary(env, arguments):
    dispatch = sendable(env, arguments)
    sent = dispatch.sent_date or fields.Date.context_today(dispatch)
    summary = fields_summary(
        dispatch,
        [
            status_change(env, dispatch, "sent"),
            change(env._("Subcontractor"), "", dispatch.subcontractor_id.display_name),
            change(env._("Date sent"), "", api_date(sent)),
            change(env._("Expected back"), "", api_date(dispatch.expected_date or dispatch._turnaround_date(sent))),
            change(
                env._("Carried by"),
                "",
                dispatch.delivery_service or visible(lambda: dispatch.courier_id.name) or "",
            ),
        ],
    )
    return with_warnings(summary, [env._("The subcontractor's people are told, and its tests can no longer change.")])


@assistant_operation(
    "subcontract_dispatch.send",
    "Send a draft subcontract dispatch, as its Send button does: it is sent with the date sent and the expected "
    "date, and the subcontractor's people are told. MediLab refuses it with what still stops it, such as no carrier, "
    "no tracking number or no expected date.",
    DISPATCH_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=send_summary,
    label=_lt("Sending a subcontract dispatch"),
    done_label=_lt("Sent a subcontract dispatch"),
    records=the_dispatch,
    confirmation=lambda env, arguments, data: env._(
        "%(dispatch)s is sent to %(subcontractor)s; its results are expected back on %(day)s.",
        dispatch=data["code"],
        subcontractor=data["subcontractor"],
        day=data["expected_back_on"],
    ),
)
def send_dispatch(env, arguments):
    dispatch = sendable(env, arguments)
    dispatch.action_send()
    return answer(env, dispatch)


def carried(env, arguments):
    """The draft dispatch its sample delivery staff take now, with the delivery service and tracking number when
    they hand it to one; refused as the Hand Over dialog refuses it."""
    dispatch = dispatch_of(env, arguments)
    in_status(env, dispatch, ("draft",))
    if not dispatch.carried_by_me:
        raise OperationRefused(env._("Only the sample delivery staff taking %s hand it over.", dispatch.code))
    refusal = dispatch._send_refusal(carrier=False)
    if refusal:
        raise OperationRefused(refusal)
    service = (arguments.get("delivery_service") or "").strip()
    tracking = (arguments.get("tracking_number") or "").strip()
    if service and not tracking:
        raise OperationRefused(env._("Ask the person for the tracking number %s gave the samples.", service))
    return dispatch, service, tracking


def hand_over_summary(env, arguments):
    dispatch, service, tracking = carried(env, arguments)
    summary = fields_summary(
        dispatch,
        [
            status_change(env, dispatch, "sent"),
            change(env._("Carried by"), "", service or visible(lambda: dispatch.courier_id.name) or ""),
            tracking and change(env._("Tracking number"), "", tracking),
            change(env._("Date sent"), "", api_date(dispatch.sent_date or fields.Date.context_today(dispatch))),
        ],
    )
    return with_warnings(summary, [env._("The dispatch is sent from now on and the subcontractor's people are told.")])


@assistant_operation(
    "subcontract_dispatch.hand_over",
    "Take a draft subcontract dispatch the person carries, as its Hand Over dialog does: the person carries it "
    "themself, or hands it to a delivery service with the tracking number it gave. The dispatch is sent from then "
    "on, with the date sent and the expected date. Only its own sample delivery staff take it.",
    {
        "type": "object",
        "properties": {
            "dispatch_id": DISPATCH_ARGUMENT,
            "delivery_service": {"type": "string", "description": "The delivery service, when the samples go by one"},
            "tracking_number": {"type": "string", "description": "The tracking number the delivery service gave"},
        },
        "required": ["dispatch_id"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=hand_over_summary,
    label=_lt("Taking a subcontract dispatch"),
    done_label=_lt("Took a subcontract dispatch"),
    records=the_dispatch,
    confirmation=lambda env, arguments, data: env._(
        "%(dispatch)s is on its way to %(subcontractor)s; its results are expected back on %(day)s.",
        dispatch=data["code"],
        subcontractor=data["subcontractor"],
        day=data["expected_back_on"],
    ),
)
def hand_over_dispatch(env, arguments):
    dispatch, service, tracking = carried(env, arguments)
    dispatch._hand_over(service or False, tracking or False)
    return answer(env, dispatch)


def sent(env, arguments):
    dispatch = editable(env, arguments)
    in_status(env, dispatch, ("sent",))
    return dispatch


@assistant_operation(
    "subcontract_dispatch.receive",
    "Mark a sent subcontract dispatch received, for a subcontractor that does not confirm it on the portal: results "
    "are entered for its tests from then on.",
    DISPATCH_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=lambda env, arguments: fields_summary(
        sent(env, arguments),
        [
            status_change(env, sent(env, arguments), "received"),
            change(env._("Received on"), "", api_date(fields.Date.context_today(sent(env, arguments)))),
        ],
    ),
    label=_lt("Marking a subcontract dispatch received"),
    done_label=_lt("Marked a subcontract dispatch received"),
    records=the_dispatch,
    confirmation=lambda env, arguments, data: env._(
        "%(dispatch)s is received by %(subcontractor)s; its results can be entered.",
        dispatch=data["code"],
        subcontractor=data["subcontractor"],
    ),
)
def receive_dispatch(env, arguments):
    dispatch = sent(env, arguments)
    dispatch.action_receive()
    return answer(env, dispatch)


def cancellable(env, arguments):
    """The draft or sent dispatch the person cancels; one whose tests have results is refused."""
    dispatch = editable(env, arguments)
    in_status(env, dispatch, ("draft", "sent"))
    if visible(lambda: dispatch.sample_test_ids.result_ids):
        raise OperationRefused(env._("%s has tests with results, so it cannot be cancelled.", dispatch.code))
    return dispatch


def cancel_summary(env, arguments):
    dispatch = cancellable(env, arguments)
    text = env._("Its tests stay outsourced with no dispatch: put them in another dispatch afterwards.")
    return with_warnings(
        fields_summary(dispatch, [status_change(env, dispatch, "cancelled")]), [{"text": text, "acknowledge": True}]
    )


@assistant_operation(
    "subcontract_dispatch.cancel",
    "Cancel a draft or sent subcontract dispatch whose tests have no result yet, such as when the subcontractor "
    "cannot take it: its tests stay outsourced and go in another dispatch, of the same or another subcontractor.",
    DISPATCH_ARGUMENTS,
    TIER_CONFIRM,
    category=CATEGORY,
    summary=cancel_summary,
    label=_lt("Cancelling a subcontract dispatch"),
    done_label=_lt("Cancelled a subcontract dispatch"),
    records=the_dispatch,
    confirmation=lambda env, arguments, data: env._(
        "%s is cancelled; its tests stay outsourced and wait for another dispatch.", data["code"]
    ),
)
def cancel_dispatch(env, arguments):
    dispatch = cancellable(env, arguments)
    dispatch.action_cancel()
    return answer(env, dispatch)


def failed_delivery(env, arguments):
    """The sent dispatch whose delivery failed, for its sample delivery staff or a person who edits dispatches."""
    dispatch = dispatch_of(env, arguments)
    in_status(env, dispatch, ("sent",))
    if not dispatch.can_report_failure:
        raise OperationRefused(
            env._(
                "Only the sample delivery staff taking %s, or a person who edits dispatches, records that its "
                "delivery failed.",
                dispatch.code,
            )
        )
    if not arguments["reason"].strip():
        raise OperationRefused(env._("Ask the person why the delivery failed."))
    return dispatch


def failure_summary(env, arguments):
    dispatch = failed_delivery(env, arguments)
    summary = fields_summary(
        dispatch, [status_change(env, dispatch, "cancelled"), change(env._("Reason"), "", arguments["reason"])]
    )
    text = env._("Its tests stay outsourced, and the heads of their departments are told to ask for the samples again.")
    return with_warnings(summary, [{"text": text, "acknowledge": True}])


@assistant_operation(
    "subcontract_dispatch.report_failed_delivery",
    "Record that the delivery of a sent subcontract dispatch failed, with the reason, as its Failed Delivery dialog "
    "does: the dispatch is cancelled, its tests stay outsourced and the heads of their departments are told, so "
    "they ask for the samples again and put the tests in a new dispatch.",
    {
        "type": "object",
        "properties": {
            "dispatch_id": DISPATCH_ARGUMENT,
            "reason": {"type": "string", "description": "Why the delivery failed, as the person said"},
        },
        "required": ["dispatch_id", "reason"],
        "additionalProperties": False,
    },
    TIER_CONFIRM,
    category=CATEGORY,
    summary=failure_summary,
    label=_lt("Recording a failed delivery"),
    done_label=_lt("Recorded a failed delivery"),
    records=the_dispatch,
    confirmation=lambda env, arguments, data: env._(
        "The failed delivery of %s is recorded; the dispatch is cancelled and the heads are told.", data["code"]
    ),
)
def report_failed_delivery(env, arguments):
    dispatch = failed_delivery(env, arguments)
    dispatch._report_failed_delivery(arguments["reason"])
    return answer(env, dispatch)
