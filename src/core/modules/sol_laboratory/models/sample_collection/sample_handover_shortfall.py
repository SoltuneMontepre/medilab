from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE
from odoo.addons.sol_laboratory.models.sample_collection.sample import FINISHED_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleShortfallBase
else:
    SampleShortfallBase = object

# The statuses of a sample still waiting for its first handover, including counter-received samples awaiting signature.
AWAITING_HANDOVER_STATUSES = ("expected", "collecting", "received")


# Mẫu: the physical samples still missing after the customer's signed handover records.
class SampleHandoverShortfall(models.Model, SampleShortfallBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # Expected physical samples that no signed handover record has handed over yet; they wait for another
        # collection or Sales cancels them. 0 before the first signed record and once the sample is finished.
        missing_count = fields.Integer(string="Missing Samples", compute="_compute_missing_count", store=True)

    @api.depends(
        "status",
        "expected_sampling_ids.group_number",
        "handover_line_ids.actual_count",
        "handover_line_ids.record_id.status",
    )
    def _compute_missing_count(self):
        for sample in self:
            signed = sample._signed_handover_lines()
            if not signed or sample.status in FINISHED_STATUSES:
                sample.missing_count = 0
                continue
            expected = sample.expected_sampling_ids._expected_count()
            sample.missing_count = max(expected - sum(signed.mapped("actual_count")), 0)

    def _signed_handover_lines(self):
        """The samples' lines on signed handover records, less those a signed correction replaces."""
        return self.sudo().handover_line_ids.filtered(lambda line: line.record_id.status == "signed")._not_replaced()

    def _awaits_handover(self, record):
        """True when a handover record other than the one given should list the sample: it waits for its first
        handover, or a signed record handed it over short, and no other draft record hands over all of it."""
        self.ensure_one()
        waiting = bool(self.missing_count) or (
            self.status in AWAITING_HANDOVER_STATUSES and not self._signed_handover_lines()
        )
        other = record._origin
        return waiting and not self.sudo().handover_line_ids.filtered(
            lambda line: (
                bool(line.record_id._origin)
                and line.record_id._origin != other
                and line.record_id.status == "draft"
                and not line.missing_count
            )
        )
