from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderCollectionProgressBase
else:
    SaleOrderCollectionProgressBase = object

# The stage of the order's sample collection task, as Sales sees it.
TASK_STAGES = {"open": "waiting", "assigned": "assigned", "in_progress": "on_the_way"}


# Đơn Hàng: where the sample collection of a confirmed order stands, for Sales, who cannot open its task or record.
class SaleOrderCollectionProgress(models.Model, SaleOrderCollectionProgressBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # Not scheduled, waiting for sample delivery staff, claimed, staff on the way, failed, or collected.
        collection_stage = fields.Selection(
            [
                ("not_scheduled", "Not scheduled"),
                ("waiting", "Waiting for staff"),
                ("assigned", "Claimed by staff"),
                ("on_the_way", "Collecting"),
                ("failed", "Collection failed"),
                ("collected", "Samples collected"),
            ],
            string="Collection Status",
            compute="_compute_collection_progress",
            compute_sudo=True,
        )
        # Why the latest collection failed, while no other collection followed it.
        collection_failure_reason = fields.Text(
            string="Failure Reason", compute="_compute_collection_progress", compute_sudo=True
        )
        # The appointment of the open or latest done collection task.
        collection_appointment = fields.Char(
            string="Appointment", compute="_compute_collection_progress", compute_sudo=True
        )
        # Sample delivery staff who claimed the open or latest done collection task.
        collection_staff = fields.Char(
            string="Sample Delivery Staff", compute="_compute_collection_progress", compute_sudo=True
        )
        # Where the open or latest done collection task takes place.
        collection_task_place = fields.Char(string="Place", compute="_compute_collection_progress", compute_sudo=True)
        # When the samples were handed over, from the latest signed handover record.
        collected_at = fields.Datetime(string="Collected At", compute="_compute_collection_progress", compute_sudo=True)
        # The customer's person who handed the samples over on the latest signed handover record.
        collected_from = fields.Char(string="Handed Over By", compute="_compute_collection_progress", compute_sudo=True)
        # Sample delivery staff who took the samples on the latest signed handover record.
        collected_by = fields.Char(string="Received By", compute="_compute_collection_progress", compute_sudo=True)

    def _compute_collection_progress(self):
        requests = self.test_request_id
        tasks_by_request = requests._collection_tasks_by_request(self.env[MODEL_TASK])
        records = self.env[MODEL_HANDOVER_RECORD].search(
            [("request_id", "in", requests.ids), ("status", "=", "signed")], order="handed_over_at desc"
        )
        for order in self:
            request = order.test_request_id
            tasks = tasks_by_request.get(request.id, self.env[MODEL_TASK])
            task = (
                tasks.filtered(lambda item: item.status in TASK_STAGES)
                or tasks.filtered(lambda item: item.status == "done" or item._collection_failed())
            )[:1]
            record = records.filtered(lambda item, request=request: item.request_id == request)[:1]
            order.collection_stage = order._collection_stage(task, record)
            order.collection_failure_reason = task.cancel_reason if task._collection_failed() else False
            order.collection_appointment = task._appointment_display() if task else False
            order.collection_staff = task.assignee_id.name or False
            order.collection_task_place = task.place or False
            order.collected_at = record.handed_over_at or False
            order.collected_from = record.handed_over_by_name or False
            order.collected_by = record.received_by_id.name or False

    def _collection_stage(self, task, record):
        """The stage of the order's open collection task, failed when its latest ended one failed, else collected once
        a handover was signed or no samples are expected; empty without a test request."""
        self.ensure_one()
        request = self.test_request_id
        if task.status in TASK_STAGES:
            return TASK_STAGES[task.status]
        if task._collection_failed():
            return "failed"
        if record or (request and not self.expects_samples):
            return "collected"
        return "not_scheduled" if request else False
