from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.models import MODEL_CANCELLATION_REQUEST, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import (
    QUOTATION_ACCEPTED,
    QUOTATION_DECLINED,
    QUOTATION_EXPIRED,
    QUOTATION_SENT,
    STATUS_CANCELLED,
    STATUS_CLAIMED,
    STATUS_COMPLETED,
    STATUS_CONFIRMED,
    STATUS_SUBMITTED,
)
from odoo.addons.sol_commerce.constants.tasks import (
    COLLECTION_START_ACTION,
    COLLECTION_START_TRIGGER,
    CONFIRMATION_ACTION,
    CONFIRMATION_TRIGGER,
    FINAL_INVOICE_ACTION,
    FOLLOW_UP_ACTION,
    FOLLOW_UP_TRIGGER,
    PAYMENT_FOLLOW_UP_ACTION,
    QUOTATION_ACTION,
    QUOTATION_APPROVAL_ACTION,
    QUOTATION_TRIGGER,
    REVISION_ACTION,
    REVISION_TRIGGER,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderBase
else:
    SaleOrderBase = object

SALESPERSON_ACTIONS = (
    QUOTATION_ACTION,
    FOLLOW_UP_ACTION,
    REVISION_ACTION,
    CONFIRMATION_ACTION,
    COLLECTION_START_ACTION,
    PAYMENT_FOLLOW_UP_ACTION,
)
# Set while Sales confirms orders.
CONFIRMING_CONTEXT = "medilab_confirming_order"


# Đơn Hàng: the tasks that keep an order on its salesperson's to-do list from the sales queue until its sample collection
# starts: the quotation, its follow-up while the customer answers or after it runs out, its revision after a decline or
# when Sales revises it, the confirmation of the accepted order, the start of its sample collection and the follow-up of
# a rejected payment. Cancelling or completing the order settles its open cancellation request.
class SaleOrder(models.Model, SaleOrderBase):
    _inherit = MODEL_SALE_ORDER

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders.filtered(
            lambda order: order.order_status == STATUS_SUBMITTED and not order.user_id
        )._create_quotation_task()
        return orders

    def write(self, vals):
        result = super().write(vals)
        if "user_id" in vals:
            self._give_quotation_task()
        return result

    def _set_status(self, status, extra=None):
        result = super()._set_status(status, extra)
        if status == STATUS_SUBMITTED:
            self._create_quotation_task()
        elif status == STATUS_CONFIRMED:
            self.env[MODEL_TASK]._close_for_document(self, CONFIRMATION_ACTION)
        elif status == STATUS_CANCELLED:
            for action in (*SALESPERSON_ACTIONS, QUOTATION_APPROVAL_ACTION, FINAL_INVOICE_ACTION):
                self.env[MODEL_TASK]._cancel_for_document(self, action)
            self.env[MODEL_CANCELLATION_REQUEST]._settle_for_cancelled_orders(self)
        elif status == STATUS_COMPLETED:
            self.env[MODEL_CANCELLATION_REQUEST]._settle_for_completed_orders(self)
        return result

    def _send_quotation(self):
        quotation = super()._send_quotation()
        tasks = self.env[MODEL_TASK]
        tasks._close_for_document(self, QUOTATION_ACTION)
        tasks._close_for_document(self, REVISION_ACTION)
        # A quotation sent without the approval it was asked for no longer waits on it.
        tasks._cancel_for_document(self, QUOTATION_APPROVAL_ACTION)
        self._create_follow_up_task()
        return quotation

    def action_revise_quotation(self):
        """Sales revising a quotation on their own, also one accepted but not feasible to confirm, gives them the task to
        send the revision in place of the follow-up and the confirmation."""
        result = super().action_revise_quotation()
        tasks = self.env[MODEL_TASK]
        tasks._close_for_document(self, FOLLOW_UP_ACTION)
        tasks._cancel_for_document(self, CONFIRMATION_ACTION)
        self._create_revision_task()
        return result

    def action_confirm_order(self):
        # Confirming an order Sales sent without an advance accepts its quotation, which leaves nothing to confirm.
        result = super(SaleOrder, self.with_context(**{CONFIRMING_CONTEXT: True})).action_confirm_order()
        self._create_collection_start_task()
        return result

    def action_start_sample_collection(
        self,
        appointment: datetime | bool = False,
        address: str | bool = False,
        duration_minutes: int = 60,
        assignee: object = False,
    ):
        result = super().action_start_sample_collection(appointment, address, duration_minutes, assignee)
        self.invalidate_recordset(["has_open_collection"])
        self.filtered("has_open_collection")._close_collection_start_task()
        # The value has no dependencies, so it is not kept: receiving the samples later ends the collection.
        self.invalidate_recordset(["has_open_collection"])
        return result

    def _close_collection_start_task(self):
        self.env[MODEL_TASK]._close_for_document(self, COLLECTION_START_ACTION)

    def _reopen_expired_quotations(self):
        super()._reopen_expired_quotations()
        tasks = self.env[MODEL_TASK]
        for order in self.sudo():
            tasks._system_tasks_of(order, FOLLOW_UP_ACTION).write({"deadline": order.payment_deadline})

    def _create_quotation_task(self):
        """Put each submitted order in the sales queue as a task, once."""
        tasks = self.env[MODEL_TASK]
        for order in self:
            if not tasks._system_tasks_of(order, QUOTATION_ACTION):
                tasks._create_for_event(QUOTATION_TRIGGER, order)

    def _create_follow_up_task(self):
        """Give the salesperson of each order whose quotation waits for the customer, or ran out unanswered, a task due
        at its payment deadline, once."""
        for order in self.sudo():
            quotation = order._latest_quotation()
            if quotation.status not in (QUOTATION_SENT, QUOTATION_EXPIRED) or order.state != "sent":
                continue
            order._create_salesperson_task(FOLLOW_UP_TRIGGER, FOLLOW_UP_ACTION, deadline=order.payment_deadline)

    def _create_answer_task(self, status):
        """Give the salesperson of each order the next step after the customer's answer to its latest quotation: to
        confirm the order once it is accepted, or to revise the quotation once it is declined."""
        if self.env.context.get(CONFIRMING_CONTEXT):
            return
        for order in self.sudo().filtered(lambda item: item.order_status not in (STATUS_CONFIRMED, STATUS_CANCELLED)):
            if status == QUOTATION_ACCEPTED:
                order._create_salesperson_task(CONFIRMATION_TRIGGER, CONFIRMATION_ACTION)
            elif status == QUOTATION_DECLINED:
                order._create_salesperson_task(REVISION_TRIGGER, REVISION_ACTION)

    def _create_revision_task(self):
        """Give the salesperson of each claimed order sent back to draft for a revision the task to send it, once."""
        for order in self.sudo().filtered(
            lambda item: (
                item.state == "draft" and item.order_status == STATUS_CLAIMED and bool(item._latest_quotation())
            )
        ):
            order._create_salesperson_task(REVISION_TRIGGER, REVISION_ACTION)

    def _hand_off_funded_advance(self):
        """Keep each order whose advance the accountant verified on its salesperson's to-do list.

        Accepting the quotation normally hands the order over, but it does nothing for an order that was sent back to
        draft for a revision. Such an order without an open task gets the task its state calls for: to send the revised
        quotation, or to confirm the order."""
        for order in self.sudo().filtered(lambda item: item.order_status not in (STATUS_CONFIRMED, STATUS_CANCELLED)):
            tasks = self.env[MODEL_TASK]
            if any(tasks._system_tasks_of(order, action) for action in SALESPERSON_ACTIONS):
                continue
            if order.state == "draft" and order._latest_quotation():
                order._create_salesperson_task(REVISION_TRIGGER, REVISION_ACTION)
            else:
                order._create_salesperson_task(CONFIRMATION_TRIGGER, CONFIRMATION_ACTION)

    def _create_collection_start_task(self):
        """Give the salesperson of each confirmed order whose samples are still expected a task to agree the collection
        with the customer and start it."""
        self.invalidate_recordset(["has_open_collection"])
        for order in self.sudo().filtered("expects_samples"):
            if not order.has_open_collection:
                order._create_salesperson_task(COLLECTION_START_TRIGGER, COLLECTION_START_ACTION)
        self.invalidate_recordset(["has_open_collection"])

    def _create_salesperson_task(self, trigger, action, **values):
        """Create the order's task of the action on its salesperson's to-do list, when it has a salesperson and no such
        task is open."""
        self.ensure_one()
        tasks = self.env[MODEL_TASK]
        person = self._salesperson_person()
        if person and not tasks._system_tasks_of(self, action):
            tasks._create_for_event(trigger, self, assignee=person, **values)

    def _give_quotation_task(self):
        """Give the open tasks of each order that wait on Sales to the order's salesperson."""
        tasks = self.env[MODEL_TASK]
        for order in self.filtered("user_id"):
            person = order._salesperson_person()
            if not person:
                continue
            for action in SALESPERSON_ACTIONS:
                for task in tasks._system_tasks_of(order, action).filtered(lambda t: t.assignee_id != person):
                    vals = {"assignee_id": person.id}
                    if task.assignee_id:
                        vals["reassign_reason"] = self.env._("The order's salesperson changed.")
                    else:
                        vals.update({"assigned_by_id": person.id, "status": "assigned"})
                    task.write(vals)

    def _salesperson_person(self):
        self.ensure_one()
        if not self.user_id:
            return self.env[MODEL_PERSON]
        return self.env[MODEL_PERSON].sudo().search([("user_id", "=", self.user_id.id)], limit=1)
