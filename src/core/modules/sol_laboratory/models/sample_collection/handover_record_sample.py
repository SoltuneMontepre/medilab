from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_LOCK_MIXIN,
    MODEL_PACKAGING_TYPE,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE,
)
from odoo.addons.sol_laboratory.constants.xml_ids import EXPECTED_SAMPLING_READER_GROUP
from odoo.addons.sol_laboratory.models.sample_collection.sample import CONDITIONS, PHYSICAL_STATES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record_sample as HandoverRecordSampleBase
else:
    HandoverRecordSampleBase = object


# Links a handover record to the samples it lists, with what was actually handed over against what was expected.
class HandoverRecordSample(models.Model, HandoverRecordSampleBase):
    _name = MODEL_HANDOVER_RECORD_SAMPLE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Handover Record Sample"
    _order = "id"
    _rec_name = "sample_id"
    # Lines of a draft record can be removed; a signed record keeps them.
    _permission_actions = ("read", "create", "edit", "delete")

    if not TYPE_CHECKING:
        # The handover record.
        record_id = fields.Many2one(MODEL_HANDOVER_RECORD, string="Handover Record", required=True, ondelete="cascade")
        # The sample handed over.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, ondelete="restrict", index=True)
        # Physical samples expected for the sample from its sampling requirements, less those signed records handed
        # over before; 0 when none were calculated.
        expected_count = fields.Integer(
            string="Expected Samples", compute="_compute_expected_count", store=True, precompute=True
        )
        # Physical samples actually handed over, which the customer confirms by signing; the expected ones to start.
        actual_count = fields.Integer(
            string="Actual Samples",
            compute="_compute_actual_count",
            store=True,
            precompute=True,
            readonly=False,
            required=True,
        )
        # Physical samples handed over beyond the expected ones; they add no test and stay with the sample.
        extra_count = fields.Integer(string="Extra Samples", compute="_compute_differences", store=True)
        # Expected physical samples not handed over; they wait for another collection or Sales cancels them.
        missing_count = fields.Integer(string="Missing Samples", compute="_compute_differences", store=True)
        # The containers and amounts the sample's sampling groups need, such as "500 mL (1 L glass bottle)", which staff
        # see while they record what was handed over.
        expected_sampling = fields.Char(
            string="Expected Sampling", compute="_compute_expected_sampling", groups=EXPECTED_SAMPLING_READER_GROUP
        )
        # Whether the sample handed over is solid, liquid, gas or semi-solid, as staff see it at the customer's site.
        physical_state = fields.Selection(PHYSICAL_STATES)
        # What the physical samples are handed over in, such as a bottle; empty until staff record the sample at the
        # site.
        packaging_type_id = fields.Many2one(
            MODEL_PACKAGING_TYPE, string="Packaging", ondelete="restrict", index="btree_not_null"
        )
        # Condition as handed over: good, unusable or insufficient; empty until staff record the sample at the site.
        condition = fields.Selection(CONDITIONS)
        # What was wrong with the sample when handed over.
        condition_note = fields.Text(string="Condition Note")

    _record_sample_unique = models.Constraint(
        "UNIQUE(record_id, sample_id)", "This sample is already on the handover record."
    )
    _actual_count_positive = models.Constraint(
        "CHECK(actual_count > 0)", "Each sample on a handover record needs at least one actual sample."
    )

    # A later collection expects only what the earlier signed records lacked. Lines of other records are not a
    # dependency, so a signed line keeps the count its customer confirmed.
    @api.depends("sample_id.expected_sampling_ids.group_number")
    def _compute_expected_count(self):
        for line in self:
            expected = line.sample_id.sudo().expected_sampling_ids._expected_count()
            line.expected_count = max(expected - line._handed_over_before(), 0)

    @api.depends("sample_id.expected_sampling_ids")
    @api.depends_context("lang")
    def _compute_expected_sampling(self):
        for line in self:
            line.expected_sampling = line.sample_id.sudo().expected_sampling_ids._describe()

    def _handed_over_before(self):
        """Physical samples of the line's sample that records signed before the line's record handed over. A record the
        line's record corrects handed over nothing more: the correction replaces it."""
        self.ensure_one()
        corrected = self.record_id._corrected_records()
        earlier = (
            self.sample_id.sudo()
            ._signed_handover_lines()
            .filtered(lambda other: other._signed_before(self) and other.record_id not in corrected)
        )
        return sum(earlier.mapped("actual_count"))

    def _signed_before(self, line):
        """True when this signed line's record was signed before the line's record, or the line's is not signed yet."""
        self.ensure_one()
        if self._origin == line._origin:
            return False
        if line.record_id.status != "signed":
            return True
        mine, theirs = self.record_id, line.record_id
        return (mine.signed_at or datetime.min, mine.id) < (theirs.signed_at or datetime.min, theirs._origin.id)

    # A sample's expected sampling is kept from its accepted quotation and never changes, so a signed line keeps its
    # actual count.
    @api.depends("expected_count")
    def _compute_actual_count(self):
        for line in self:
            line.actual_count = line.expected_count or 1

    @api.depends("expected_count", "actual_count")
    def _compute_differences(self):
        for line in self:
            # A sample with nothing expected has no difference to show.
            expected = line.expected_count or line.actual_count
            line.extra_count = max(line.actual_count - expected, 0)
            line.missing_count = max(expected - line.actual_count, 0)

    @api.onchange("sample_id")
    def _onchange_sample_id(self):
        sample = self.sample_id
        if not sample or sample._signed_handover_lines():
            return
        if sample.received_count:
            self.actual_count = sample.received_count
        if sample.physical_state and not self.physical_state:
            self.physical_state = sample.physical_state
        if sample.packaging_type_id and not self.packaging_type_id:
            self.packaging_type_id = sample.packaging_type_id
        if sample.condition and not self.condition:
            self.condition = sample.condition
        if sample.condition_note and not self.condition_note:
            self.condition_note = sample.condition_note

    def _fill_receipt(self, vals):
        """Write a sample's receipt details on the line: all of them while the line records no condition yet, and once
        it does only those it leaves empty."""
        self.ensure_one()
        recorded = bool(self.condition)
        updates = {key: value for key, value in vals.items() if key != "sample_id" and not (recorded and self[key])}
        if updates:
            self.write(updates)

    @api.model_create_multi
    def create(self, vals_list):
        self._check_draft(self.env[MODEL_HANDOVER_RECORD].browse([vals["record_id"] for vals in vals_list]))
        return super().create(vals_list)

    def write(self, vals):
        self._check_draft(self.record_id)
        return super().write(vals)

    def unlink(self):
        self._check_draft(self.record_id)
        return super().unlink()

    def _check_draft(self, records):
        if any(record.status == "signed" for record in records):
            raise UserError(self.env._("Samples on a signed handover record cannot be changed."))

    def _not_replaced(self):
        """The lines whose sample no signed correction of their record lists: a correction replaces the record it
        corrects for its samples."""
        return self.filtered(
            lambda line: (
                line.sample_id
                not in line.record_id.sudo()
                .correction_ids.filtered(lambda correction: correction.status == "signed")
                .sample_ids.sample_id
            )
        )
