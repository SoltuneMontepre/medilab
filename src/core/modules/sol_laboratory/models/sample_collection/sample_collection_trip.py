from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE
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
