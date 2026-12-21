from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_COLLECTION_FAILURE, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskCollectionFailureBase
else:
    TaskCollectionFailureBase = object


# Nhiệm Vụ: a collection trip on which the customer hands nothing over ends as a failed collection with its reason; its
# samples wait for another collection.
class TaskCollectionFailure(models.Model, TaskCollectionFailureBase):
    _name = MODEL_TASK
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # True when the current user may record that their started collection failed: no record of its trip is signed.
        can_fail_collection = fields.Boolean(compute="_compute_can_fail_collection")

    @api.depends("status", "assignee_id", "document_model", "document_id")
    @api.depends_context("uid")
    def _compute_can_fail_collection(self):
        for task in self:
            task.can_fail_collection = (
                task.is_mine and task.status == "in_progress" and task._is_collection_trip() and not task._trip_signed()
            )

    def action_collection_failed(self, reason):
        """End the person's started collection as failed, with the reason the customer handed nothing over: its samples
        go back to expected, its draft handover record is deleted and the task is cancelled. Refused once the customer
        signed a record of the trip."""
        tasks = self._own_tasks()
        for task in tasks:
            if not task._is_collection_trip() or task.status != "in_progress":
                raise UserError(self.env._("Start the collection of %s before recording that it failed.", task.name))
            if task._trip_signed():
                raise UserError(
                    self.env._(
                        "The customer signed a handover record of %s: confirm the samples' arrival with Samples "
                        "Arrived instead.",
                        task.name,
                    )
                )
        reason = (reason or "").strip()
        if not reason:
            raise UserError(self.env._("Give the reason the collection failed."))
        tasks._discard_trip_start()
        tasks.write({"status": "cancelled", "cancel_reason": reason})
        tasks._notify_collection_failed()
        return True

    def action_undo_collection_start(self):
        """Take back the start of the person's collection, for instance pressed by mistake: its samples go back to
        expected, its draft handover record is deleted and the task is assigned again. Refused once the customer signed
        a record of the trip."""
        tasks = self._own_tasks()
        for task in tasks:
            if not task._is_collection_trip() or task.status != "in_progress":
                raise UserError(self.env._("%s is not a collection that has started.", task.name))
            if task._trip_signed():
                raise UserError(
                    self.env._(
                        "The customer signed a handover record of %s: confirm the samples' arrival with Samples "
                        "Arrived instead.",
                        task.name,
                    )
                )
        tasks._discard_trip_start()
        tasks.write({"status": "assigned"})
        return True

    def _discard_trip_start(self):
        """Put the collecting samples of the trips back to expected and delete the drafts of the records that list them."""
        for task in self:
            samples = task._collection_samples()
            drafts = task._trip_records().filtered(
                lambda record, samples=samples: record.status == "draft" and record.sample_ids.sample_id <= samples
            )
            task._release_uncollected()
            drafts.unlink()

    def _collection_failed(self):
        """Whether this task is a collection that ended as failed; False for an empty recordset."""
        task = self[:1]
        return bool(task.status == "cancelled" and task.cancel_reason and task._is_collection_trip())

    def _notify_collection_failed(self):
        """Tell whoever arranges another collection that the collections failed; E-commerce tells the order's
        salesperson."""

    def action_open_collection_failure(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Collection Failed"),
            "res_model": MODEL_COLLECTION_FAILURE,
            "view_mode": "form",
            "target": "new",
            "context": {"default_task_id": self.id},
        }
