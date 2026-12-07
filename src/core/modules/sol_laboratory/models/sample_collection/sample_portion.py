from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE,
    MODEL_SAMPLE_PORTION,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLING_SNAPSHOT_MIXIN,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_portion as SamplePortionBase
else:
    SamplePortionBase = object


# Phần Mẫu
class SamplePortion(models.Model, SamplePortionBase):
    _name = MODEL_SAMPLE_PORTION
    _inherit = [MODEL_SAMPLING_SNAPSHOT_MIXIN, MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Sample Portion"
    _order = "sample_id, code"
    _rec_name = "code"
    _permission_actions = ("read",)

    if not TYPE_CHECKING:
        # The sample the portion is split from.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, ondelete="cascade", index=True, readonly=True)
        # The sample's lab code followed by the portion's number, printed on its label.
        code = fields.Char(required=True, readonly=True)
        # The department that tests the portion.
        department_id = fields.Many2one(MODEL_DEPARTMENT, required=True, ondelete="restrict", readonly=True)
        # The sample tests the portion is for.
        test_ids = fields.Many2many(MODEL_SAMPLE_TEST, string="Tests", readonly=True)

    _code_unique = models.Constraint("UNIQUE(code)", "A sample portion's code must be unique.")
