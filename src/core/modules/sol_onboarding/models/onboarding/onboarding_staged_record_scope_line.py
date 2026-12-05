from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    AI_BATCH_ROWS,
    AI_CATALOG_SIZE,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    STAGED_TO_REVIEW,
    SUGGESTED_AI,
    SUGGESTED_RULES,
)
from odoo.addons.sol_onboarding.constants.xml_ids import SCOPE_LINE_LIST_VIEW
from odoo.addons.sol_onboarding.services.adapters.base import StagedValues
from odoo.addons.sol_onboarding.services.parameter_ai import AiUnavailable, refine_parameters
from odoo.addons.sol_onboarding.services.parameter_rules import ParameterName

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

    def _refine_with_ai(self) -> dict:
        """Have Claude refine the parameters of the scope lines among these records, when Settings holds a key, and
        return what the run's log says of it: the lines refined, or why the AI was unavailable. A line the AI gives no
        parameters for keeps the rules' ones, and so does every line when the AI is unavailable."""
        lines = self.sudo().filtered(lambda record: record.kind == KIND_SCOPE_LINE)
        if not lines:
            return {}
        api_key = (self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("onboarding_ai_api_key") or "").strip()
        if not api_key:
            return {}
        # The lines of a row with several methods share its parameters, so a row is sent once, by the key of a line.
        groups = {}
        for line in lines:
            values = line._effective_values()
            content = (values.get("test_vi", ""), values.get("test_name", ""), values.get("limit", ""))
            groups[content] = groups.get(content, lines.browse()) | line
        rows = [
            {
                "key": group[0].external_key,
                "test_vi": test_vi,
                "test_en": test_en,
                "limit": limit,
                "rules": [
                    {"name_en": names.get("name", ""), "name_vi": names.get("name_vi", "")}
                    for names in (parameter._effective_values() for parameter in group[0].parameter_record_ids)
                ],
            }
            for (test_vi, test_en, limit), group in groups.items()
        ]
        english = self.env[MODEL_TEST_PARAMETER].sudo().with_context(lang="en_US")
        catalog = english.search([], order="name", limit=AI_CATALOG_SIZE).mapped("name")
        answered, reason = {}, ""
        for start in range(0, len(rows), AI_BATCH_ROWS):
            try:
                answered |= refine_parameters(api_key, rows[start : start + AI_BATCH_ROWS], catalog)
            except AiUnavailable as error:
                reason = str(error)
                break
        refined = 0
        for row, group in zip(rows, groups.values(), strict=True):
            parameters = lines.browse()
            for name in answered.get(row["key"], ()):
                parameters |= group[0]._ai_parameter(name)
            if parameters:
                group.write({"parameter_record_ids": [Command.set(parameters.ids)], "suggested_by": SUGGESTED_AI})
                refined += len(group)
        return {"ai_unavailable": reason} if reason else {"ai_lines": refined}

    def _ai_parameter(self, name: ParameterName):
        """The staged test parameter of a name the AI gave this scope line. A parameter of the same key staged from the
        same page is the AI's now, since the AI names it; one of another page or run is kept as it is."""
        self.ensure_one()
        key = name.name_en.lower()
        values = {"name": name.name_en, "name_vi": name.name_vi}
        staged = self._resolve_need(KIND_TEST_PARAMETER, key)
        if not staged:
            item = StagedValues(KIND_TEST_PARAMETER, key, values, self.lang, suggested_by=SUGGESTED_AI)
            return self._stage(self.snapshot_id, [item])
        if staged.snapshot_id == self.snapshot_id and staged.state == STAGED_TO_REVIEW:
            staged.write({"source_values": values, "suggested_by": SUGGESTED_AI})
        return staged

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
