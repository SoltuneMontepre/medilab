from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command, Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record as HandoverRecordCorrectionBase
else:
    HandoverRecordCorrectionBase = object


# Biên Bản Giao Nhận Mẫu: a signed record corrected by a new record while the trip's samples have not arrived. The
# correction lists the corrected record's samples with what it holds and, once the customer signs it, replaces that
# record for its samples; the corrected record stays signed and is only shown.
class HandoverRecordCorrection(models.Model, HandoverRecordCorrectionBase):
    _name = MODEL_HANDOVER_RECORD
    _inherit = MODEL_HANDOVER_RECORD

    if not TYPE_CHECKING:
        # The signed record this one corrects; empty for a record that corrects none.
        corrected_record_id = fields.Many2one(
            MODEL_HANDOVER_RECORD,
            string="Corrects",
            readonly=True,
            copy=False,
            index=True,
            ondelete="restrict",
        )
        # The records that correct this one.
        correction_ids = fields.One2many(MODEL_HANDOVER_RECORD, "corrected_record_id", string="Corrections")
        # The latest record that corrects this one, draft or signed.
        correction_id = fields.Many2one(MODEL_HANDOVER_RECORD, string="Corrected By", compute="_compute_correction_id")
        # True when the current user may correct the signed record now.
        can_correct = fields.Boolean(compute="_compute_can_correct")

    @api.depends("correction_ids")
    def _compute_correction_id(self):
        for record in self:
            record.correction_id = record.correction_ids.sorted("id", reverse=True)[:1]

    @api.depends("status", "correction_ids.status", "received_by_id", "sample_ids.sample_id.status")
    @api.depends_context("uid")
    def _compute_can_correct(self):
        for record in self:
            record.can_correct = bool(record.id) and not record._correction_refusal()

    def _correction_refusal(self):
        """Why the person may not correct the record now; False when they may: it is signed and not corrected by a
        signed record, they may create records and took its samples, and a sample it lists is still collecting on their
        started collection."""
        self.ensure_one()
        record = self.sudo()
        if record.status != "signed":
            return self.env._("Only a signed handover record is corrected; change the draft instead.")
        corrected_by = record.correction_ids.filtered(lambda correction: correction.status == "signed")
        if corrected_by:
            return self.env._(
                "Handover record %(record)s is corrected by %(correction)s; correct that record instead.",
                record=record.code,
                correction=corrected_by[:1].code,
            )
        if not self._may_create_correction():
            return self.env._("You may not correct handover record %s.", record.code)
        if record.received_by_id != self.env[MODEL_PERSON]._current():
            return self.env._("Only the staff member who took the samples corrects handover record %s.", record.code)
        if not self._correcting_trip():
            return self.env._(
                "Handover record %s is corrected only while its samples are still on your started collection.",
                record.code,
            )
        return False

    def _may_create_correction(self):
        """Whether the person may create a handover record with its samples, which correcting needs."""
        return (
            self._has_permission("create")
            and self.env[MODEL_HANDOVER_RECORD_SAMPLE]._has_permission("create")
            and bool(self._filtered_access("read"))
        )

    def _correcting_trip(self):
        """The person's started collection task whose trip the record belongs to while a sample it lists is still
        collecting on it, with full rights; none otherwise."""
        self.ensure_one()
        record = self.sudo()
        person = self.env[MODEL_PERSON]._current()
        tasks = self.env[MODEL_TASK].sudo()
        samples = record.sample_ids.sample_id
        if not person or not samples:
            return tasks
        for task in tasks.search(
            Domain("type_id.code", "=", SAMPLE_COLLECTION_CODE)
            & Domain("assignee_id", "=", person.id)
            & Domain("status", "=", "in_progress")
            & (
                (Domain("document_model", "=", MODEL_TEST_REQUEST) & Domain("document_id", "=", record.request_id.id))
                | (Domain("document_model", "=", MODEL_SAMPLE) & Domain("document_id", "in", samples.ids))
            )
        ):
            collecting = task._collection_samples().filtered(lambda sample: sample.status == "collecting")
            if record in task._trip_records() and collecting & samples:
                return task
        return tasks

    def _corrected_records(self):
        """The records this one corrects, the one it names first, then the one that one corrects and so on; none for an
        empty recordset."""
        records = self.browse()
        record = self[:1].sudo().corrected_record_id
        while record and record not in records:
            records |= record
            record = record.corrected_record_id
        return records

    def _correct(self):
        """The draft record that corrects the signed record: one already waiting for the customer's signature, or a new
        one taken by the same staff member that lists the record's samples with what it holds. Refused unless the person
        may correct it now."""
        self.ensure_one()
        refusal = self._correction_refusal()
        if refusal:
            if not self._may_create_correction():
                raise AccessError(refusal)
            raise UserError(refusal)
        record = self.sudo()
        draft = record.correction_ids.filtered(lambda correction: correction.status == "draft")[:1]
        if draft:
            return draft.with_env(self.env)
        lines = record.sample_ids
        values = lines.copy_data()
        for line, line_values in zip(lines, values, strict=True):
            line_values.pop("record_id", None)
            # The count is computed, so copying leaves it out.
            line_values["actual_count"] = line.actual_count
        return self.create(
            {
                "request_id": record.request_id.id,
                "handed_over_at": record.handed_over_at,
                "handed_over_by_name": record.handed_over_by_name,
                "received_by_id": record.received_by_id.id,
                "corrected_record_id": record.id,
                "sample_ids": [Command.create(line_values) for line_values in values],
            }
        )

    def action_correct(self):
        """Open the draft record that corrects the signed record, creating it the first time."""
        return self._correct()._get_records_action()
