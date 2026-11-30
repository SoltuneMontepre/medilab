from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.orders import QUOTATION_SENT, STATUS_CANCELLED, STATUS_SUBMITTED
from odoo.addons.sol_commerce.constants.tasks import (
    FOLLOW_UP_ACTION,
    FOLLOW_UP_TRIGGER,
    QUOTATION_ACTION,
    QUOTATION_TRIGGER,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderBase
else:
    SaleOrderBase = object

SALESPERSON_ACTIONS = (QUOTATION_ACTION, FOLLOW_UP_ACTION)


# Đơn Hàng: the quotation task that follows an order from the sales queue to its first quotation, and the follow-up
# task that keeps a sent quotation with its salesperson until the customer answers.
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
        elif status == STATUS_CANCELLED:
            for action in SALESPERSON_ACTIONS:
                self.env[MODEL_TASK]._cancel_for_document(self, action)
        return result

    def _send_quotation(self):
        quotation = super()._send_quotation()
        self.env[MODEL_TASK]._close_for_document(self, QUOTATION_ACTION)
        self._create_follow_up_task()
        return quotation

    def action_revise_quotation(self):
        result = super().action_revise_quotation()
        self.env[MODEL_TASK]._close_for_document(self, FOLLOW_UP_ACTION)
        return result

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
        """Give the salesperson of each order whose quotation waits for the customer a task due at its payment
        deadline, once."""
        tasks = self.env[MODEL_TASK]
        for order in self.sudo():
            quotation = order._latest_quotation()
            if quotation.status != QUOTATION_SENT or order.state != "sent":
                continue
            person = order._salesperson_person()
            if not person or tasks._system_tasks_of(order, FOLLOW_UP_ACTION):
                continue
            tasks._create_for_event(FOLLOW_UP_TRIGGER, order, assignee=person, deadline=order.payment_deadline)

    def _give_quotation_task(self):
        """Give the open quotation and follow-up tasks of each order to the order's salesperson."""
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
