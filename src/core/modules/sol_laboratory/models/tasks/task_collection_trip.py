from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_COLLECTION_START,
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
# handover record staff fill at the customer's site; confirming the arrival receives what the signed record lists and
# ends the trip. Nobody marks a trip done by hand.
class TaskCollectionTrip(models.Model, TaskCollectionTripBase):
    _name = MODEL_TASK
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # True for a sample collection task that names the sample or the test request it collects for.
        is_collection = fields.Boolean(compute="_compute_is_collection")
        # Samples the collection task is for, with their codes, types and states before the trip starts.
        collection_sample_ids = fields.Many2many(
            MODEL_SAMPLE,
            compute="_compute_collection_sample_ids",
            string="Samples",
            groups="sol_laboratory.group_permission_sample_read_all",
        )
        # True when the current user may confirm that the task's collected samples arrived at the laboratory: a sample is
        # collecting and its request lets staff receive it.
        can_confirm_arrival = fields.Boolean(compute="_compute_can_confirm_arrival")
        # True while a signed handover record lists a sample of the collection in good condition that has not arrived.
        awaits_arrival = fields.Boolean(compute="_compute_awaits_arrival")
        # True once the customer signed a handover record of the trip, which the samples' arrival comes after.
        trip_signed = fields.Boolean(compute="_compute_trip_signed")
        # True while a sample of the handover table waits for labels to be printed, to be marked attached, or to be handed
        # over, which the matching bulk button acts on.
        has_labels_to_print = fields.Boolean(compute="_compute_handover_bulk")
        has_labels_to_attach = fields.Boolean(compute="_compute_handover_bulk")
        has_samples_to_hand_over = fields.Boolean(compute="_compute_handover_bulk")
        # True when the current user took the collection and its trip has a handover record, draft or signed, to open.
        can_open_trip_record = fields.Boolean(compute="_compute_can_open_trip_record")

    @api.depends("type_id", "document_model", "document_id")
    def _compute_is_collection(self):
        for task in self:
            task.is_collection = task._is_collection_trip()

    @api.depends("type_id", "document_model", "document_id")
    def _compute_collection_sample_ids(self):
        for task in self:
            task.collection_sample_ids = task._collection_samples()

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

    @api.depends("status", "assignee_id", "document_model", "document_id")
    def _compute_trip_signed(self):
        for task in self:
            task.trip_signed = task._is_collection_trip() and task._trip_signed()

    @api.depends("status", "document_model", "document_id")
    def _compute_awaits_arrival(self):
        for task in self:
            task.awaits_arrival = task.status in OPEN_STATUSES and bool(task.sudo()._signed_lines())

    @api.depends("status", "assignee_id", "document_model", "document_id")
    @api.depends_context("uid")
    def _compute_can_open_trip_record(self):
        for task in self:
            task.can_open_trip_record = (
                task.is_mine and task.status in ("in_progress", "done") and bool(task._trip_record())
            )

    def _signed_lines(self):
        """The lines of signed handover records that list a still collecting sample of the collection in good
        condition, less those a signed correction replaces: what Samples Arrived receives."""
        self.ensure_one()
        collecting = self._collection_samples().filtered(lambda sample: sample.status == "collecting")
        return (
            self.env[MODEL_HANDOVER_RECORD_SAMPLE]
            .search(
                [
                    ("sample_id", "in", collecting.ids),
                    ("record_id.status", "=", "signed"),
                ]
            )
            ._not_replaced()
            .filtered(lambda line: line.condition == "good")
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

    def _trip_records(self):
        """The handover records of the trip, latest first, with full rights: the drafts of the request the assignee
        takes, and the records the customer signed for a sample of the task since the task was created."""
        self.ensure_one()
        task = self.sudo()
        samples = task._collection_samples()
        records = self.env[MODEL_HANDOVER_RECORD].sudo()
        if not samples or not task.assignee_id:
            return records
        signed = (
            Domain("status", "=", "signed")
            & Domain("signed_at", ">=", task.create_date)
            & Domain("sample_ids.sample_id", "in", samples.ids)
        )
        return records.search(
            Domain("request_id", "in", samples.request_id.ids)
            & Domain("received_by_id", "=", task.assignee_id.id)
            & (Domain("status", "=", "draft") | signed),
            order="id desc",
        )

    def _trip_record(self):
        """The handover record the task opens: the latest draft staff fill at the customer's site, else the latest
        record the customer signed on the trip, or none."""
        records = self._trip_records()
        return records.filtered(lambda record: record.status == "draft")[:1] or records[:1]

    def _trip_signed(self):
        """True once the customer signed a handover record of the trip."""
        return any(record.status == "signed" for record in self._trip_records())

    def _samples_to_collect(self):
        return self._collection_samples().filtered(
            lambda sample: sample.status == "expected" or sample.missing_count > 0
        )

    def action_open_start_collection(self):
        self.ensure_one()
        task = self._own_tasks()
        if not task._is_collection_trip():
            return self.action_start()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Start Collection"),
            "res_model": MODEL_COLLECTION_START,
            "view_mode": "form",
            "target": "new",
            "context": {"default_task_id": self.id},
        }

    def action_start(self):
        result = super().action_start()
        for task in self.sudo().filtered(lambda task: task._is_collection_trip()):
            # A sample handed over short is collected again without changing its status.
            samples = task._samples_to_collect()
            if not samples:
                continue
            samples._start_collection()
            # The trip's draft record lists every sample it collects, also a draft the collector already had.
            draft = task._trip_records().filtered(lambda record: record.status == "draft")[:1]
            if draft:
                draft._list_samples(samples)
                continue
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
        the laboratory, and end the trip. Refused while no record of the trip is signed."""
        tasks = self._own_tasks()
        received = self.env[MODEL_SAMPLE]
        for task in tasks:
            if not task._is_collection_trip() or task.status != "in_progress":
                raise UserError(self.env._("Start the collection of %s before confirming its arrival.", task.name))
            lines = task._signed_lines()
            if not lines and not task._trip_signed():
                raise UserError(
                    self.env._(
                        "Have the customer sign the handover record of %s before confirming the samples' arrival.",
                        task.name,
                    )
                )
            received |= self.env[MODEL_SAMPLE]._receive_on_arrival(lines, storage_location)
        tasks._end_trip()
        return received

    def _end_trip(self):
        """Mark the trips done and put the samples they did not bring back, still collecting, back to expected."""
        open_trips = self.filtered(lambda task: task.status in OPEN_STATUSES)
        open_trips.write({"status": "done", "done_at": fields.Datetime.now()})
        self._release_uncollected()
        self._drop_unsigned_corrections()

    def action_done(self):
        trips = self.filtered(lambda task: task._is_collection_trip())
        if trips:
            raise UserError(
                self.env._(
                    "%s ends when its samples arrive, with Samples Arrived, or as a failed collection.", trips[0].name
                )
            )
        return super().action_done()

    def action_cancel(self):
        trips = self.sudo().filtered(lambda task: task._is_collection_trip())
        trips._check_nothing_awaits_arrival()
        result = super().action_cancel()
        trips._release_uncollected()
        trips._drop_unsigned_corrections()
        return result

    def _drop_unsigned_corrections(self):
        """Delete the draft corrections of the trips' signed records: once a trip ends, its records are no longer
        corrected on it."""
        for task in self:
            task._trip_records().filtered(
                lambda record: record.status == "draft" and bool(record.corrected_record_id)
            ).unlink()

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
        """Open the handover record of the trip, draft or signed, as the person may read it."""
        self.ensure_one()
        record = self._trip_record()
        if not record:
            raise UserError(self.env._("Start the collection of %s first.", self.name))
        return record.with_env(self.env)._get_records_action()

    @api.depends("type_id", "document_model", "document_id", "status")
    def _compute_handover_bulk(self):
        for task in self:
            steps = set(task._handover_table_samples().mapped("handover_step"))
            task.has_labels_to_print = "print" in steps
            task.has_labels_to_attach = "attach" in steps
            task.has_samples_to_hand_over = "hand_over" in steps

    def _handover_samples(self, step):
        """The samples of the collection that wait for the given handover step."""
        self.ensure_one()
        return self._handover_table_samples()._in_step(step)

    def _handover_table_samples(self):
        """The samples the task's handover table lists."""
        self.ensure_one()
        return self._collection_samples()

    def action_print_task_labels(self):
        self.ensure_one()
        samples = self._handover_samples("print")
        if not samples:
            raise UserError(self.env._("No label is left to print."))
        return samples.action_print_label_step()

    def action_attach_task_labels(self):
        self.ensure_one()
        samples = self._handover_samples("attach")
        if not samples:
            raise UserError(self.env._("No printed label is waiting to be attached."))
        samples.action_attach_label()

    def action_hand_over_task_samples(self):
        self.ensure_one()
        samples = self._handover_samples("hand_over")
        if not samples:
            raise UserError(self.env._("No sample is ready to hand over: print and attach its label first."))
        samples.action_hand_over_step()
