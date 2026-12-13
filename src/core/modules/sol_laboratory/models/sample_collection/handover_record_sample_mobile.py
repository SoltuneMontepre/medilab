from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD_SAMPLE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record_sample as HandoverRecordSampleMobileBase
else:
    HandoverRecordSampleMobileBase = object


# Links a handover record to the samples it lists: what Medilab Mobile reads of each.
class HandoverRecordSampleMobile(models.Model, HandoverRecordSampleMobileBase):
    _name = MODEL_HANDOVER_RECORD_SAMPLE
    _inherit = MODEL_HANDOVER_RECORD_SAMPLE

    def _mobile_values(self, customer_visible, conditions, states, sampling_visible):
        """The line as the record's screen lists it, with the values staff entered at the site and, for a person who
        reads expected sampling, the containers and amounts its sample's groups need; the sample is named as the web's
        form names it."""
        self.ensure_one()
        sample = self.sample_id.sudo()
        packaging = self.sudo().packaging_type_id
        return {
            "sample_id": sample.id,
            "code": sample.code or "",
            "sample_type": sample.sample_type_id.display_name or "",
            "customer_sample_name": (sample.customer_sample_name or "") if customer_visible else None,
            "expected_count": self.expected_count,
            "actual_count": self.actual_count,
            "expected_sampling": sample.expected_sampling_ids._groups() if sampling_visible else [],
            "physical_state": states.get(self.physical_state or "", ""),
            "physical_state_code": self.physical_state or None,
            "packaging_type": packaging.name or "",
            "packaging_type_id": packaging.id or None,
            "condition": conditions.get(self.condition or "", ""),
            "condition_code": self.condition or None,
            "condition_note": self.condition_note or "",
        }
