from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    ACTION_UPDATE,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    STAGED_ACCEPTED,
    STAGED_TO_REVIEW,
    SUGGESTED_AI,
    SUGGESTED_RULES,
)
from odoo.addons.sol_onboarding.constants.xml_ids import SCOPE_LINE_FORM_VIEW, SCOPE_LINE_LIST_VIEW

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
        # What the rules did, or why the AI chose, to suggest the parameters of a scope line.
        suggestion_note = fields.Char(string="Why Suggested")
        # Method code of a scope line.
        line_method = fields.Char(string="Method", compute="_compute_scope_line")
        # Name of the staged sample type of a scope line's material, to review or accepted.
        line_material = fields.Char(string="Material", compute="_compute_scope_line")
        # Vietnamese name of the staged sample type of a scope line's material.
        line_material_vi = fields.Char(string="Vietnamese Material", compute="_compute_scope_line")
        # English test name of a scope line.
        line_test_name = fields.Char(string="Test Name", compute="_compute_scope_line")
        # Vietnamese test name of a scope line.
        line_test_vi = fields.Char(string="Vietnamese Test Name", compute="_compute_scope_line")
        # Code of the certificate whose list a scope line comes from.
        line_certificate = fields.Char(string="Certificate", compute="_compute_scope_line")
        # Testing field the list gives a scope line's method under.
        line_field = fields.Char(string="Scope Testing Field", compute="_compute_scope_line")
        # Staged method, sample type and live parameters a scope line needs.
        need_ids = fields.Many2many(
            MODEL_ONBOARDING_STAGED_RECORD, string="Staged Records", compute="_compute_need_ids"
        )
        # Limit of a scope line, as the list gives it.
        line_limit = fields.Char(string="Limit", compute="_compute_scope_line")
        # True when a scope line has a parameter and a sample type, the one of its material counted.
        scope_line_complete = fields.Boolean(string="Complete", compute="_compute_scope_line")

    @api.depends("kind", "source_values", "edited_values", "parent_id", "parameter_record_ids.state", *SCOPE_PICKS)
    def _compute_scope_line(self):
        for record in self:
            values = record._effective_values() if record.kind == KIND_SCOPE_LINE else {}
            key = values.get("sample_type_key")
            sample_type = record._resolve_need(KIND_SAMPLE_TYPE, key) if key else self.browse()
            # A method key is the certificate's code and the method's, or the method's code alone.
            record.line_method = (values.get("method_key") or "").rpartition(": ")[2]
            record.line_material = sample_type.name or ""
            record.line_material_vi = sample_type._effective_values().get("name_vi") or "" if sample_type else ""
            record.line_test_name = values.get("test_name") or ""
            record.line_test_vi = values.get("test_vi") or ""
            record.line_certificate = record.parent_id.display_value or "" if values else ""
            record.line_field = record._line_field_name() if values else ""
            record.line_limit = values.get("limit") or ""
            record.scope_line_complete = bool(
                values
                and (record._live_parameter_records() or record.extra_parameter_ids)
                and (sample_type or record.extra_sample_type_ids)
            )

    @api.depends("kind", "source_values", "edited_values", "parameter_record_ids.state")
    def _compute_need_ids(self):
        for record in self:
            if record.kind != KIND_SCOPE_LINE:
                record.need_ids = False
                continue
            method, sample_type, parameters = record._line_needs()
            record.need_ids = method | sample_type | parameters

    def _line_field_name(self) -> str:
        """The name of the testing field of a scope line's method: the one it was given, else its staged field's."""
        method = self._line_needs()[0]
        if not method:
            return ""
        field = method._needs().get("field_id", self.browse())
        return method.field_id.name or field.name or ""

    def _live_parameter_records(self):
        """The staged parameters of a scope line that are to review or accepted; a rejected suggestion does not count."""
        return self.parameter_record_ids.filtered(lambda record: record.state in (STAGED_TO_REVIEW, STAGED_ACCEPTED))

    def _complete_scope_lines(self):
        """The complete scope lines of a staged certificate that are to review, in the order they were staged."""
        return self.child_ids.filtered(
            lambda child: (
                child.kind == KIND_SCOPE_LINE and child.state == STAGED_TO_REVIEW and child.scope_line_complete
            )
        ).sorted("id")

    def _line_needs(self):
        """The staged method, sample type and live parameters of a scope line, each empty when it has none."""
        needs = self._needs()
        return (
            needs.get("method_id", self.browse()),
            needs.get("sample_type_id", self.browse()),
            (self._live_parameter_records()),
        )

    def _unconfirmed_needs(self):
        """The staged records a scope line needs that are to review with a match still to confirm or clear."""
        method, sample_type, parameters = self._line_needs()
        return (method | sample_type | parameters).filtered(
            lambda need: need.state == STAGED_TO_REVIEW and need.match_suggested
        )

    def _accept_scope_line(self, model):
        """Accept a complete scope line of an accepted certificate. A line whose needs have matches to confirm is
        refused; its method, sample type and parameters still to review are accepted, a confirmed update excepted, whose
        matched record is used unchanged; then the line is created on the certificate, or the line the certificate
        already has with the same method, parameters and sample types is linked."""
        if not self.scope_line_complete:
            raise UserError(self.env._("%s needs at least one parameter and one sample type.", self._describe()))
        certificate = self.parent_id
        if certificate.state != STAGED_ACCEPTED:
            self._refuse_need(model._fields["certificate_id"])
        method, sample_type, parameters = self._line_needs()
        if not method:
            self._refuse_need(model._fields["method_id"])
        if unconfirmed := self._unconfirmed_needs():
            raise UserError(
                self.env._(
                    "Confirm or clear the suggested matches of %s first.",
                    format_list(self.env, [need._describe() for need in unconfirmed]),
                )
            )
        for need in method | sample_type | parameters:
            if need.state == STAGED_TO_REVIEW and need.action != ACTION_UPDATE:
                need._accept_one()
        parameter_ids = self.env[MODEL_TEST_PARAMETER].browse(parameters.mapped("record_id")) | self.extra_parameter_ids
        sample_type_ids = self.env[MODEL_SAMPLE_TYPE].browse(sample_type.record_id) | self.extra_sample_type_ids
        lab_certificate = self.env[MODEL_ACCREDITATION_CERTIFICATE].browse(certificate.record_id)
        lab_method = self.env[MODEL_TESTING_METHOD].browse(method.record_id)
        existing = model.search(
            [("certificate_id", "=", lab_certificate.id), ("method_id", "=", lab_method.id)]
        ).filtered(lambda line: line.parameter_ids == parameter_ids and line.sample_type_ids == sample_type_ids)
        line = existing[:1] or model.create(
            {
                "certificate_id": lab_certificate.id,
                "method_id": lab_method.id,
                "parameter_ids": [Command.set(parameter_ids.ids)],
                "sample_type_ids": [Command.set(sample_type_ids.ids)],
            }
        )
        self._accept_line_ways(parameter_ids, lab_method, sample_type_ids)
        self._mark_accepted(line)

    @api.model
    def _carry_scope_picks(self, old, new):
        """Give the scope line that supersedes the old ones the parameters and sample types picked on them, and their
        edited limit rows."""
        new._carry_edited_limits(old)
        new.write({name: [Command.set((new[name] | old.mapped(name)).ids)] for name in SCOPE_PICKS})

    def action_open_scope_lines(self):
        """The scope lines of a staged certificate, in a list that edits the selected lines at once."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Scope Lines of %s", self.external_key),
            "res_model": self._name,
            "views": [(self.env.ref(SCOPE_LINE_LIST_VIEW).id, "list"), (self.env.ref(SCOPE_LINE_FORM_VIEW).id, "form")],
            "domain": [("parent_id", "=", self.id), ("kind", "=", KIND_SCOPE_LINE)],
            "context": {"search_default_to_review": 1},
        }
