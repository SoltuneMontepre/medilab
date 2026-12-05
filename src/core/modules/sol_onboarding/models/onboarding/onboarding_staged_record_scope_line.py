from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TYPE, MODEL_TEST_PARAMETER
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    SUGGESTED_AI,
    SUGGESTED_RULES,
)
from odoo.addons.sol_onboarding.constants.xml_ids import SCOPE_LINE_LIST_VIEW

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_record as OnboardingStagedRecordScopeLineBase
else:
    OnboardingStagedRecordScopeLineBase = object

# What the administrator picks on a scope line, which a line that supersedes it takes over.
SCOPE_PICKS = ("parameter_record_ids", "extra_parameter_ids", "extra_sample_type_ids")


# Bản Ghi Chờ Duyệt: a scope line, one row and method of a list of accredited tests, which the administrator completes.
class OnboardingStagedRecordScopeLine(models.Model, OnboardingStagedRecordScopeLineBase):
    _inherit = MODEL_ONBOARDING_STAGED_RECORD

    if not TYPE_CHECKING:
        # Staged test parameters a scope line covers, as suggested or picked.
        parameter_record_ids = fields.Many2many(
            MODEL_ONBOARDING_STAGED_RECORD,
            "medilab_onboarding_staged_record_parameter_rel",
            "scope_line_id",
            "parameter_record_id",
            string="Suggested Parameters",
            domain=[("kind", "=", KIND_TEST_PARAMETER)],
        )
        # Laboratory test parameters the administrator picks for a scope line.
        extra_parameter_ids = fields.Many2many(MODEL_TEST_PARAMETER, string="Parameters")
        # Laboratory sample types the administrator picks for a scope line, besides the one of its material.
        extra_sample_type_ids = fields.Many2many(MODEL_SAMPLE_TYPE, string="Sample Types")
        # Where the suggestions of a scope line come from: the rules or the AI.
        suggested_by = fields.Selection([(SUGGESTED_RULES, "Rules"), (SUGGESTED_AI, "AI")], string="Suggested By")
        # Method code of a scope line.
        line_method = fields.Char(string="Method", compute="_compute_scope_line")
        # Name of the staged sample type of a scope line's material, to review or accepted.
        line_material = fields.Char(string="Material", compute="_compute_scope_line")
        # English test name of a scope line.
        line_test_name = fields.Char(string="Test Name", compute="_compute_scope_line")
        # Limit of a scope line, as the list gives it.
        line_limit = fields.Char(string="Limit", compute="_compute_scope_line")
        # True when a scope line has a parameter and a sample type, the one of its material counted.
        scope_line_complete = fields.Boolean(string="Complete", compute="_compute_scope_line")

    @api.depends("kind", "source_values", "edited_values", *SCOPE_PICKS)
    def _compute_scope_line(self):
        for record in self:
            values = record._effective_values() if record.kind == KIND_SCOPE_LINE else {}
            key = values.get("sample_type_key")
            sample_type = record._resolve_need(KIND_SAMPLE_TYPE, key) if key else self.browse()
            # A method key is the certificate's code and the method's, or the method's code alone.
            record.line_method = (values.get("method_key") or "").rpartition(": ")[2]
            record.line_material = sample_type.name or ""
            record.line_test_name = values.get("test_name") or ""
            record.line_limit = values.get("limit") or ""
            record.scope_line_complete = bool(
                values
                and (record.parameter_record_ids or record.extra_parameter_ids)
                and (sample_type or record.extra_sample_type_ids)
            )

    @api.model
    def _carry_scope_picks(self, old, new):
        """Give the scope line that supersedes the old ones the parameters and sample types picked on them."""
        new.write({name: [Command.set((new[name] | old.mapped(name)).ids)] for name in SCOPE_PICKS})

    def action_open_scope_lines(self):
        """The scope lines of a staged certificate, in a list that edits the selected lines at once."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Scope Lines of %s", self.external_key),
            "res_model": self._name,
            "views": [(self.env.ref(SCOPE_LINE_LIST_VIEW).id, "list"), (False, "form")],
            "domain": [("parent_id", "=", self.id), ("kind", "=", KIND_SCOPE_LINE)],
            "context": {"search_default_to_review": 1},
        }
