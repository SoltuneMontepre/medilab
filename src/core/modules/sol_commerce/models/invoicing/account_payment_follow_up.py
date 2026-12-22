from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT
from odoo.addons.sol_commerce.constants.orders import STATUS_CANCELLED
from odoo.addons.sol_commerce.constants.tasks import PAYMENT_FOLLOW_UP_ACTION, PAYMENT_FOLLOW_UP_TRIGGER
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_account_payment as AccountPaymentBase
else:
    AccountPaymentBase = object


# Phiếu thu: a payment the accountant rejected gives the salesperson of its order a task to follow up with the customer,
# with the reason, done once a new payment of the order is recorded.
class AccountPaymentFollowUp(models.Model, AccountPaymentBase):
    _inherit = MODEL_ACCOUNT_PAYMENT

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        received = payments.filtered(lambda payment: payment.payment_type == "inbound")
        self.env[MODEL_TASK]._close_for_document(received.order_id, PAYMENT_FOLLOW_UP_ACTION)
        return payments

    def action_reject_payment(self):
        result = super().action_reject_payment()
        self._create_follow_up_task()
        return result

    def _create_follow_up_task(self):
        """Give the salesperson of each rejected payment's order a task to follow up with the customer, with the reason,
        and tell them, once. An order without a salesperson leaves the task in the Sales queue. Loading data tells
        nobody."""
        tasks = self.env[MODEL_TASK]
        actor = self.env[MODEL_PERSON]._current()
        for payment in self.sudo():
            order = payment.order_id
            if not order or order.order_status == STATUS_CANCELLED:
                continue
            if tasks._system_tasks_of(order, PAYMENT_FOLLOW_UP_ACTION):
                continue
            person = order._salesperson_person()
            assigned = {"assignee_id": person.id, "assigned_by_id": person.id, "status": "assigned"} if person else {}
            created = tasks._create_for_event(
                PAYMENT_FOLLOW_UP_TRIGGER, order, note=payment.rejection_reason, **assigned
            )
            if person and person != actor and not self.env.context.get("install_mode"):
                for task in created:
                    tasks._tell_assignee(task)

    @api.model
    def _follow_up_rejected_payments(self):
        """Give each order whose last payment the accountant rejected, before such a rejection left a task, the task to
        follow up with the customer, and remove the activities the rejections left instead. Safe to run twice."""
        payments = self.sudo()
        rejected = payments.search(
            [("state", "=", "canceled"), ("rejection_reason", "!=", False), ("reviewed_at", "!=", False)],
            order="reviewed_at desc",
        )
        self.env["mail.activity"].sudo().search(
            [("res_model", "=", self._name), ("res_id", "in", rejected.ids)]
        ).unlink()
        latest = {}
        for payment in rejected:
            if payment.order_id:
                latest.setdefault(payment.order_id, payment)
        if not latest:
            return
        since = min(payment.reviewed_at for payment in latest.values())
        recorded = payments.search(
            [("payment_type", "=", "inbound"), ("create_date", ">", since), ("state", "!=", "canceled")]
        )
        for order, payment in latest.items():
            later = recorded.filtered(
                lambda item, order=order, payment=payment: (
                    item.order_id == order and item.create_date > payment.reviewed_at
                )
            )
            if not later:
                payment._create_follow_up_task()
