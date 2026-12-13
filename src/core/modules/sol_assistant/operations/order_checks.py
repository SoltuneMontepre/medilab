"""What the order form's buttons and dialogs refuse, checked before the person is asked, so no change is offered that
MediLab would refuse. A check calls the order's own checks where they only read; where a check needs the change's values
in place, the change is rehearsed and undone."""

from odoo import fields
from odoo.exceptions import AccessError

from odoo.addons.sol_assistant.constants.commerce import (
    COLLECTION_DIALOG,
    FINISHED_ORDER_STATUSES,
    MODEL_ORDER,
    QUOTATION_DIALOG,
    REVIEW_WAITING,
)
from odoo.addons.sol_assistant.services.operations import OperationRefused
from odoo.addons.sol_laboratory.constants.feasibility import IMPACT_NONE
from odoo.addons.sol_laboratory.constants.models import MODEL_COMMITTED_DATE_CHANGE, MODEL_TEST_REQUEST


class Rehearsed(Exception):
    """Undoes a rehearsal once its checks passed."""


def undo():
    raise Rehearsed


def rehearse(env, steps):
    """Do what a button does up to its change, such as setting its dialog's values, then undo it all: what it refuses
    is raised."""
    try:
        with env.cr.savepoint():
            steps()
            undo()
    except Rehearsed:
        pass


def may_create(env):
    env[MODEL_ORDER].check_access("create")


def may_claim(env, order):
    if not order._has_permission("edit"):
        raise AccessError(env._("You may not claim orders."))
    if order.order_status != "submitted" or order.user_id:
        raise OperationRefused(env._("Order %s is already claimed.", order.name))


def may_revise(env, order):
    rehearse(env, order.action_revise_quotation)


def may_send(env, order, values, deadline):
    """What the Send quotation button and its dialog refuse, with the dialog's payment choices and deadline set on the
    order; the total the quotation is sent with, once the button dated it for that day's prices."""
    if not deadline or deadline <= fields.Datetime.now():
        raise OperationRefused(env._("Give a payment deadline that is still to come."))

    sent = {}

    def steps():
        order.with_context(**{QUOTATION_DIALOG: True}).action_send_quotation()
        order.write({**values, "payment_deadline": deadline})
        order._check_no_pending_collection()
        order._assign_samples()
        order._check_quotation_can_be_sent()
        sent["total"] = order.amount_total

    rehearse(env, steps)
    return sent["total"]


def may_record_agreement(env, order, reference):
    order.check_access("write")
    if not order.can_record_agreement:
        raise OperationRefused(
            env._(
                "A customer's written agreement is recorded only for a sent revision whose advance earlier payments "
                "cover. A first quotation is accepted when its advance is paid: record the payment instead."
            )
        )
    if not reference.strip():
        raise OperationRefused(env._("Ask the person where the customer agreed."))
    order._latest_quotation()._check_explicit_acceptance()


def may_confirm(env, order):
    """What confirming refuses; the laboratory's answers that do not refuse it are returned as its warning."""
    order.check_access("write")
    order._check_can_be_confirmed()
    rehearse(env, order._check_feasible_to_confirm)
    answers = order._feasibility_answers()
    code, causes = order._feasibility_warning(answers)
    if not code:
        return ""
    reason = env[MODEL_TEST_REQUEST].sudo()._feasibility_reason_text(code, answers.get("earliest_date"))
    return "\n".join(text for text in (reason, causes) if isinstance(text, str) and text)


def may_change_date(env, order):
    if order.order_status != "confirmed" or not order.test_request_id:
        raise OperationRefused(env._("Only a confirmed order's expected return date is changed."))
    env[MODEL_COMMITTED_DATE_CHANGE].check_access("create")


def may_start_collection(env, order):
    # Without an appointment the button checks the order and opens its dialog.
    rehearse(env, order.with_context(**{COLLECTION_DIALOG: True}).action_start_sample_collection)


def may_cancel(env, order, reason):
    if not reason.strip():
        raise OperationRefused(env._("Ask the person why the order is cancelled."))
    order.check_access("write")
    if order.order_status in FINISHED_ORDER_STATUSES:
        raise OperationRefused(env._("Order %s cannot be cancelled.", order.name))
    message = order._cancellation_block_message() if order.order_status == "confirmed" else False
    if message:
        raise OperationRefused(message)
    order._check_no_pending_collection()
    if order.locked:
        raise OperationRefused(env._("Order %s is locked; it is unlocked before it is cancelled.", order.name))


def may_check_priority(env, order):
    order.check_access("write")
    order._check_priority_request()


def may_request_review(env, order):
    may_check_priority(env, order)
    if order.priority_impact in (False, IMPACT_NONE) or order.priority_review_status == REVIEW_WAITING:
        raise OperationRefused(env._("The priority request of order %s needs no review now.", order.name))


def may_decline_priority(env, order):
    order.check_access("write")
    if order.priority_request != "requested":
        raise OperationRefused(env._("Order %s has no priority request to decline.", order.name))


def may_offer_earliest_date(env, order):
    order.check_access("write")
    if not order.priority_earliest_date:
        raise OperationRefused(env._("Check the priority request first to know the earliest date."))
    order._check_requested_date(order.priority_earliest_date)


def may_check_feasibility(env, order):
    order.check_access("write")
    if not order.confirmation_warning:
        raise OperationRefused(env._("Both answers of order %s are yes; there is nothing to check again.", order.name))
