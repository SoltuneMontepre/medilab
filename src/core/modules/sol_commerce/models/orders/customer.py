from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.tasks import DUPLICATE_REVIEW_ACTION, DUPLICATE_REVIEW_TRIGGER
from odoo.addons.sol_laboratory.constants.models import MODEL_CUSTOMER, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_customer as CustomerBase
else:
    CustomerBase = object


# Khách Hàng: a customer flagged as a possible duplicate, such as a self-registered one whose tax code or citizen ID
# matches another, waits for Sales in a task, done once Sales clears the flag or merges it into the customer it matched.
class Customer(models.Model, CustomerBase):
    _inherit = MODEL_CUSTOMER

    @api.model_create_multi
    def create(self, vals_list):
        customers = super().create(vals_list)
        customers._create_duplicate_review_task()
        return customers

    def write(self, vals):
        result = super().write(vals)
        if "duplicate_of_id" in vals:
            if vals["duplicate_of_id"]:
                self._create_duplicate_review_task()
            else:
                self.env[MODEL_TASK]._close_for_document(self, DUPLICATE_REVIEW_ACTION)
        return result

    def action_merge_duplicate(self):
        # The merge deletes the flagged customer, so its review is done before.
        self.env[MODEL_TASK]._close_for_document(self, DUPLICATE_REVIEW_ACTION)
        return super().action_merge_duplicate()

    def unlink(self):
        self.env[MODEL_TASK]._cancel_for_document(self, DUPLICATE_REVIEW_ACTION)
        return super().unlink()

    def _create_duplicate_review_task(self):
        """Put each customer flagged as a possible duplicate in the Sales queue as a task, once."""
        tasks = self.env[MODEL_TASK]
        for customer in self.sudo().filtered("duplicate_of_id"):
            if not tasks._system_tasks_of(customer, DUPLICATE_REVIEW_ACTION):
                tasks._create_for_event(DUPLICATE_REVIEW_TRIGGER, customer)
