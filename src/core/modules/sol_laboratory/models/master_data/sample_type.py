from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_CODE_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE_TYPE,
    MODEL_SAMPLING_REQUIREMENT,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_type as SampleTypeBase
else:
    SampleTypeBase = object


# Loại Mẫu
class SampleType(models.Model, SampleTypeBase):
    _name = MODEL_SAMPLE_TYPE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_ARCHIVE_MIXIN, MODEL_CODE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Sample Type"
    _parent_store = True
    _order = "code"
    _rec_names_search = ("name", "code")
    _permission_actions = ("create", "edit", "archive", "delete")

    if not TYPE_CHECKING:
        # Unique code of the sample type, such as LM.0001; filled from a sequence when left empty.
        code = fields.Char(required=True, copy=False, index="trigram")
        # Sample type name in each language.
        name = fields.Char(required=True, translate=True, index="trigram")
        # The broader sample type this one belongs to; empty for a top-level type.
        parent_id = fields.Many2one(MODEL_SAMPLE_TYPE, ondelete="restrict", index=True)
        # Ids of the sample type and all its ancestors, such as 2/7/, so filtering by a type finds its children in one query.
        parent_path = fields.Char(index=True)
        # Narrower sample types that belong to this one.
        child_ids = fields.One2many(MODEL_SAMPLE_TYPE, "parent_id", string="Sub-types")
        # The amount, container and preservation each testing method needs of the sample type.
        sampling_requirement_ids = fields.One2many(
            MODEL_SAMPLING_REQUIREMENT, "sample_type_id", string="Sampling Requirements of Methods"
        )
        # How to collect the sample, in each language.
        sampling_requirements = fields.Text(translate=True)
        # How to store the sample before and after testing, such as "2-8 °C, away from light", in each language.
        storage_conditions = fields.Text(translate=True)
        # True when the laboratory keeps the sample after testing.
        is_retained = fields.Boolean(string="Retained After Testing")
        # Number of days the sample is kept after testing.
        retention_days = fields.Integer()
        # What to do with the sample right after testing, in each language.
        post_test_requirements = fields.Text(translate=True)
        # How to dispose of the sample after the retention period, in each language.
        disposal_method = fields.Text(translate=True)
        # False when the sample type is archived.
        active = fields.Boolean(default=True)

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a sample type must be unique.")

    def write(self, vals):
        result = super().write(vals)
        if "parent_id" in vals:
            # A scope line on an ancestor covers its narrower types, so the moved types follow their new ancestors.
            ways = (
                self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE]
                .sudo()
                .search([("sample_type_id", "child_of", self.ids)])
                .parameter_method_id
            )
            self.env[MODEL_ACCREDITATION_CERTIFICATE]._recompute_accreditation(ways.method_id)
        return result
