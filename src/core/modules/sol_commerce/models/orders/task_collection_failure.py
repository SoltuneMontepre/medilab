from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.notifications import EVENT_COLLECTION_FAILED
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskCollectionFailureBase
else:
    TaskCollectionFailureBase = object


# Nhiệm Vụ: the salesperson of an order is told when its collection fails, and gets a task to arrange another one.
class TaskCollectionFailure(models.Model, TaskCollectionFailureBase):
    _inherit = MODEL_TASK

    def _notify_collection_failed(self):
        super()._notify_collection_failed()
        orders = self.env[MODEL_SALE_ORDER].sudo()
        for task in self.sudo():
            order = orders.search([("test_request_id", "=", task.document_id)], limit=1)
            salesperson = order.user_id
            if not salesperson:
                continue
            order._create_collection_start_task()
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_COLLECTION_FAILED,
                order,
                f"task:{task.id}:collection_failed",
                lambda env, task=task, order=order: env._(
                    "The collection of %(order)s failed: %(reason)s. Arrange another collection.",
                    order=order.name,
                    reason=task.cancel_reason,
                ),
                subject=order.name,
                partners=salesperson.partner_id,
            )
