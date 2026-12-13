from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_PORTION,
)
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_PORTION_READER_GROUPS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SamplePortionsBase
else:
    SamplePortionsBase = object


# Mẫu: the way each test of the sample takes, the departments it goes to and the portions it is split into for them.
class SamplePortions(models.Model, SamplePortionsBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # Portions the laboratory split the sample into; empty for a sample tested whole.
        portion_ids = fields.One2many(
            MODEL_SAMPLE_PORTION, "sample_id", string="Portions", groups=SAMPLE_PORTION_READER_GROUPS
        )

    def _mark_labels_printed(self):
        """Split the samples whose labels are printed for the first time; a reprint splits nothing."""
        first_printed = self.sudo().filtered(lambda sample: not sample.label_printed_at)
        super()._mark_labels_printed()
        self.env[MODEL_SAMPLE_PORTION]._split_samples(first_printed.ids)

    @api.model
    def _search_by_label(self, code):
        """The sample of a scanned lab code or portion code, as the person may read it, and the portion scanned."""
        code = (code or "").strip()
        portion = self.env[MODEL_SAMPLE_PORTION].sudo().search([("code", "=", code)], limit=1)
        domain = Domain("id", "=", portion.sample_id.id) if portion else Domain("code", "=", code)
        return self.search(domain, limit=1), portion

    def _way_by_test(self):
        self.ensure_one()
        defaults = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].search(
            [
                ("parameter_id", "in", self.test_ids.parameter_id.ids),
                ("sample_type_id", "=", self.sample_type_id.id),
                ("is_default", "=", True),
                ("parameter_method_id.department_id", "!=", False),
            ]
        )
        default_of = {default.parameter_id.id: default.parameter_method_id for default in defaults}
        # A test keeps to the way the customer accepted, and so to its department; the default way outsources a test
        # accepted on a subcontracted way. A test with neither takes the way the Lab Head routed it to.
        return {
            test: next(
                (
                    way
                    for way in (test.accepted_method_id, default_of.get(test.parameter_id.id), test.parameter_method_id)
                    if way and way.department_id
                ),
                test.accepted_method_id or test.parameter_method_id,
            )
            for test in self.test_ids
        }

    def action_open_department_handover(self):
        """Hand the selected samples over to a department they can all still go to."""
        return self.env[MODEL_DEPARTMENT_HANDOVER]._open_for(self)

    def _departments_to_hand_over(self):
        """The departments that test the sample and have no handover of it yet."""
        self.ensure_one()
        sample = self.sudo()
        return sample._test_departments() - sample.handover_ids.department_id
