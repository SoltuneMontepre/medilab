from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_ARRIVAL,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskCollectionTripBase
else:
    TaskCollectionTripBase = object

# The field of a sample that names the document a collection task is on.
SAMPLE_OF_DOCUMENT = {MODEL_SAMPLE: "id", MODEL_TEST_REQUEST: "request_id"}
OPEN_STATUSES = ("assigned", "in_progress")


# Nhiệm Vụ: the collection trip of a sample collection task. Starting it sets the samples collecting and opens the draft
# handover record staff fill at the customer's site; confirming the arrival receives what the signed record lists.
class TaskCollectionTrip(models.Model, TaskCollectionTripBase):
    _name = MODEL_TASK
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # True for a sample collection task that names the sample or the test request it collects for.
        is_collection = fields.Boolean(compute="_compute_is_collection")
        # True when the current user may confirm that the task's collected samples arrived at the laboratory: a sample is
        # collecting and its request lets staff receive it.
        can_confirm_arrival = fields.Boolean(compute="_compute_can_confirm_arrival")
        # True while a signed handover record lists a sample of the collection in good condition that has not arrived.
        awaits_arrival = fields.Boolean(compute="_compute_awaits_arrival")

    @api.depends("type_id", "document_model", "document_id")
    def _compute_is_collection(self):
        for task in self:
            task.is_collection = task._is_collection_trip()

    @api.depends("status", "assignee_id", "document_model", "document_id")
    @api.depends_context("uid")
    def _compute_can_confirm_arrival(self):
        for task in self:
            task.can_confirm_arrival = (
                task.is_mine
                and task.status == "in_progress"
                and task._is_collection_trip()
                and any(
                    sample.status == "collecting" and not sample.receipt_notice
                    for sample in task.sudo()._collection_samples()
                )
            )

    @api.depends("status", "document_model", "document_id")
    def _compute_awaits_arrival(self):
        for task in self:
            task.awaits_arrival = task.status in OPEN_STATUSES and bool(task.sudo()._signed_lines())

    def _signed_lines(self):
        """The lines of signed handover records that list a still collecting sample of the collection in good
        condition: what Samples Arrived receives."""
        self.ensure_one()
        collecting = self._collection_samples().filtered(lambda sample: sample.status == "collecting")
        return self.env[MODEL_HANDOVER_RECORD_SAMPLE].search(
            [
                ("sample_id", "in", collecting.ids),
                ("record_id.status", "=", "signed"),
                ("condition", "=", "good"),
            ]
        )

    def _is_collection_trip(self):
        self.ensure_one()
        task = self.sudo()
        return (
            task.type_id.code == SAMPLE_COLLECTION_CODE
            and bool(task.document_id)
            and (task.document_model or "") in SAMPLE_OF_DOCUMENT
        )

    def _collection_samples(self):
        """The samples the collection task is for, as the person may read them: its sample, or the samples of its test
        request. Any other task is for none."""
        self.ensure_one()
        samples = self.env[MODEL_SAMPLE]
        if not self._is_collection_trip():
            return samples
        field = SAMPLE_OF_DOCUMENT[self.document_model or ""]
        return samples.search([(field, "=", self.document_id)], order="code, id")

    def _trip_record(self):
        """The draft handover record staff fill for the task's samples at the customer's site: the latest draft of the
        request that the assignee takes, or none."""
        self.ensure_one()
        request = self.sudo()._collection_samples().request_id[:1]
        if not request or not self.assignee_id:
            return self.env[MODEL_HANDOVER_RECORD]
        return (
            self.env[MODEL_HANDOVER_RECORD]
            .sudo()
            .search(
                [
                    ("request_id", "=", request.id),
                    ("status", "=", "draft"),
                    ("received_by_id", "=", self.assignee_id.id),
                ],
                order="id desc",
                limit=1,
            )
        )

    def action_start(self):
        result = super().action_start()
        for task in self.sudo().filtered(lambda task: task._is_collection_trip()):
            # A sample handed over short is collected again without changing its status.
            samples = task._collection_samples().filtered(
                lambda sample: sample.status == "expected" or sample.missing_count > 0
            )
            if not samples:
                continue
            samples._start_collection()
            if not task._trip_record():
                request = samples.request_id[:1]
                contact = request.report_recipient_id or request.customer_id.partner_id
                self.env[MODEL_HANDOVER_RECORD].sudo().create(
                    {
                        "request_id": request.id,
                        "handed_over_by_name": contact.name or request.customer_id.display_name,
                        "received_by_id": task.assignee_id.id,
                        "sample_ids": [Command.create({"sample_id": sample.id}) for sample in samples],
                    }
                )
        return result

    def action_confirm_arrival(self, storage_location=None):
        """Receive the samples of the trip that a signed handover record lists in good condition, once they are back at
        the laboratory. Refused while no record of them is signed."""
        tasks = self._own_tasks()
        received = self.env[MODEL_SAMPLE]
        for task in tasks:
            if not task._is_collection_trip() or task.status != "in_progress":
                raise UserError(self.env._("Start the collection of %s before confirming its arrival.", task.name))
            lines = task._signed_lines()
            if not lines:
                raise UserError(
                    self.env._(
                        "Have the customer sign the handover record of %s before confirming the samples' arrival.",
                        task.name,
                    )
                )
            received |= self.env[MODEL_SAMPLE]._receive_on_arrival(lines, storage_location)
        return received

    def action_done(self):
        trips = self._own_tasks().filtered(lambda task: task._is_collection_trip())
        trips._check_nothing_awaits_arrival()
        result = super().action_done()
        trips._release_uncollected()
        return result

    def action_cancel(self):
        trips = self.sudo().filtered(lambda task: task._is_collection_trip())
        trips._check_nothing_awaits_arrival()
        result = super().action_cancel()
        trips._release_uncollected()
        return result

    def _check_nothing_awaits_arrival(self):
        """Refuse to end a collection whose signed samples are still on their way: only Samples Arrived receives them."""
        for task in self:
            if task._signed_lines():
                raise UserError(
                    self.env._(
                        "The signed handover record of %s lists samples that have not arrived: confirm them with "
                        "Samples Arrived first.",
                        task.name,
                    )
                )

    def _release_uncollected(self):
        """Put the samples a finished collection did not bring back, still collecting, back to expected: they wait for
        another collection."""
        for task in self:
            task._collection_samples().filtered(lambda sample: sample.status == "collecting").write(
                {"status": "expected"}
            )

    def action_open_arrival(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Samples Arrived"),
            "res_model": MODEL_SAMPLE_ARRIVAL,
            "view_mode": "form",
            "target": "new",
            "context": {"default_task_id": self.id},
        }

    def action_open_trip_record(self):
        """Open the handover record the collection fills, as the person may read it."""
        self.ensure_one()
        record = self._trip_record()
        if not record:
            raise UserError(self.env._("Start the collection of %s first.", self.name))
        return record.with_env(self.env)._get_records_action()
