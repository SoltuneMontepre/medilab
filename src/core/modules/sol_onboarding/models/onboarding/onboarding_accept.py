from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_GROUP,
    MODEL_TESTING_FIELD,
)
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_ACCEPT, MODEL_ONBOARDING_STAGED_RECORD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_accept as OnboardingAcceptBase
else:
    OnboardingAcceptBase = object


# Chấp Nhận Bản Ghi Chờ Duyệt
class OnboardingAccept(models.TransientModel, OnboardingAcceptBase):
    _name = MODEL_ONBOARDING_ACCEPT
    _description = "Accept Staged Record"

    if not TYPE_CHECKING:
        # The staged records to accept.
        staged_record_ids = fields.Many2many(MODEL_ONBOARDING_STAGED_RECORD, string="Staged Records", required=True)
        # Code of the testing field to create.
        code = fields.Char(string="Code")
        # Testing field of the testing method to create.
        field_id = fields.Many2one(MODEL_TESTING_FIELD, string="Testing Field")
        # Main group of the test parameter to create.
        main_group_id = fields.Many2one(
            MODEL_PARAMETER_GROUP, string="Main Group", domain="[('child_ids', '=', False)]"
        )
        # Department that tests the way of testing to create.
        department_id = fields.Many2one(MODEL_DEPARTMENT, string="Department", domain=DEPARTMENT_DOMAIN)
        # True when a staged record, or a record one needs, misses the code.
        code_needed = fields.Boolean(string="Code Needed", compute="_compute_needed")
        # True when a staged record, or a record one needs, misses the testing field.
        field_needed = fields.Boolean(string="Testing Field Needed", compute="_compute_needed")
        # True when a staged record, or a record one needs, misses the main group.
        main_group_needed = fields.Boolean(string="Main Group Needed", compute="_compute_needed")
        # True when a staged record, or a record one needs, misses the department.
        department_needed = fields.Boolean(string="Department Needed", compute="_compute_needed")
        # One "Value: records" line per value asked, naming the staged records that miss it.
        asked_for = fields.Text(string="Asked For", compute="_compute_needed")

    @api.depends("staged_record_ids")
    def _compute_needed(self):
        for wizard in self:
            missing = wizard.staged_record_ids._missing_values()
            wizard.code_needed = "code" in missing
            wizard.field_needed = "field_id" in missing
            wizard.main_group_needed = "main_group_id" in missing
            wizard.department_needed = "department_id" in missing
            wizard.asked_for = "\n".join(
                f"{self._fields[key]._description_string(self.env)}: "
                f"{format_list(self.env, [record._describe() for record in records])}"
                for key, records in missing.items()
            )

    def action_confirm(self):
        """Write each value to every staged record that misses it, then accept the staged records."""
        self.ensure_one()
        for key, records in self.staged_record_ids._missing_values().items():
            records.write({key: self[key]})
        return self.staged_record_ids.action_accept()
