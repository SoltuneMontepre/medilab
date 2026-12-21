from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_SAMPLE, MODEL_TASK, MODEL_TEST_REQUEST
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE
from odoo.addons.sol_laboratory.models.sample_collection.sample import RECEIPT_STATUS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleCollectionTripBase
else:
    SampleCollectionTripBase = object


# Mẫu: its collection at the customer's site, from the moment sample delivery staff leave for it to its arrival at the
# laboratory, with what the handover record the customer signed holds.
class SampleCollectionTrip(models.Model, SampleCollectionTripBase):
    _name = MODEL_SAMPLE
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # True when the current user claimed a collection of this sample and may start it.
        can_start_collection = fields.Boolean(compute="_compute_collection_trip_actions")
        # True when the current user is collecting this sample and may open its handover record.
        can_open_trip_record = fields.Boolean(compute="_compute_collection_trip_actions")
        # True once the customer signed a handover record of the collection the current user took.
        trip_signed = fields.Boolean(compute="_compute_collection_trip_actions")
        # True when the current user may confirm that this collected sample arrived at the laboratory.
        can_confirm_collection_arrival = fields.Boolean(compute="_compute_collection_trip_actions")
        # True when the current user may record that their started collection of this sample failed.
        can_fail_collection = fields.Boolean(compute="_compute_collection_trip_actions")

    @api.depends("status")
    @api.depends_context("uid")
    def _compute_collection_trip_actions(self):
        for sample in self:
            task = sample._my_collection_task()
            sample.can_start_collection = task.can_start
            sample.can_open_trip_record = task.status == "in_progress" and task.can_open_trip_record
            sample.trip_signed = task.trip_signed
            sample.can_confirm_collection_arrival = task.can_confirm_arrival and task.trip_signed
            sample.can_fail_collection = task.can_fail_collection

    def _my_collection_task(self):
        """The open collection task for this sample (directly or via its request) that the current user claimed."""
        self.ensure_one()
        tasks = self.env[MODEL_TASK]
        person = self.env[MODEL_PERSON]._current()
        if not person or not self.id:
            return tasks
        direct = tasks.search(
            [
                ("type_id.code", "=", SAMPLE_COLLECTION_CODE),
                ("document_model", "=", MODEL_SAMPLE),
                ("document_id", "=", self.id),
                ("assignee_id", "=", person.id),
                ("status", "in", ("assigned", "in_progress")),
            ],
            order="id desc",
            limit=1,
        )
        if direct or not self.request_id:
            return direct
        return tasks.search(
            [
                ("type_id.code", "=", SAMPLE_COLLECTION_CODE),
                ("document_model", "=", MODEL_TEST_REQUEST),
                ("document_id", "=", self.request_id.id),
                ("assignee_id", "=", person.id),
                ("status", "in", ("assigned", "in_progress")),
            ],
            order="id desc",
            limit=1,
        )

    def _collection_trip_task(self):
        task = self._my_collection_task()
        if not task:
            raise UserError(self.env._("You have no collection of %s to carry out.", self.code))
        return task

    def action_start_collection(self):
        self._collection_trip_task().action_start()

    def action_open_trip_record(self):
        return self._collection_trip_task().action_open_trip_record()

    def action_open_collection_arrival(self):
        return self._collection_trip_task().action_open_arrival()

    def action_open_collection_failure(self):
        return self._collection_trip_task().action_open_collection_failure()

    def action_undo_collection_start(self):
        return self._collection_trip_task().action_undo_collection_start()

    def _start_collection(self):
        """Set the expected samples collecting: sample delivery staff leave to collect them at the customer's site. The
        caller checks the trip is theirs; the samples follow with full rights."""
        self.sudo().filtered(lambda sample: sample.status == "expected").write({"status": "collecting"})

    def _settle_at_site(self, lines):
        """Reject the collecting samples the signed record lists as unusable, cancelling their tests, and put those it
        lists as insufficient on hold, with their physical sample count, packaging, state and note recorded at the
        site; neither is received."""
        for line in lines.sudo().filtered(lambda line: line.condition != "good"):
            sample = line.sample_id
            if sample.status != "collecting":
                continue
            sample.write(
                {
                    "physical_state": line.physical_state or sample.physical_state,
                    "received_count": line.actual_count,
                    "packaging_type_id": line.packaging_type_id.id,
                    "condition": line.condition,
                    "condition_note": line.condition_note,
                    "status": RECEIPT_STATUS[line.condition],
                }
            )
            if line.condition == "insufficient":
                sample._tell_department_heads()
            else:
                sample.test_ids._cancel()

    def _check_may_receive(self):
        """Refuse a person who may neither edit samples nor record their receipt."""
        if not (self._has_permission("edit") or self._has_intake_only_access()):
            raise AccessError(self.env._("You may not record the receipt of samples."))

    def _receive_on_arrival(self, lines, storage_location=None):
        """Receive the collecting samples the signed lines list in good condition, with the state, number of physical
        samples, packaging and note the record holds and the storage place staff enter, and record who received them and
        when."""
        self._check_may_receive()
        lines = lines.sudo().filtered(lambda line: line.condition == "good" and line.sample_id.status == "collecting")
        lines.sample_id._check_receipt_allowed()
        unknown = lines.filtered(lambda line: not (line.physical_state or line.sample_id.physical_state))
        if unknown:
            raise UserError(
                self.env._(
                    "Record whether %s is solid, liquid, gas or semi-solid on the handover record before confirming "
                    "its arrival.",
                    format_list(self.env, unknown.sample_id.mapped("code")),
                )
            )
        for line in lines:
            sample = line.sample_id
            sample.write(
                {
                    "physical_state": line.physical_state or sample.physical_state,
                    "received_count": line.actual_count,
                    "packaging_type_id": line.packaging_type_id.id,
                    "condition": "good",
                    "condition_note": line.condition_note,
                    "storage_location": storage_location or sample.storage_location,
                    "status": "received",
                }
            )
        received = lines.sample_id
        received._record_receipt()
        return received.with_env(self.env)
