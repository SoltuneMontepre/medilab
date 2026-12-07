from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_GROUP,
    MODEL_TESTING_FIELD,
)
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    ACTION_UPDATE,
    KIND_MODELS,
    KIND_SCOPE_LINE,
    STAGED_REJECTED,
    STAGED_TO_REVIEW,
    VALUE_KEYS,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_record as OnboardingStagedRecordReviewBase
else:
    OnboardingStagedRecordReviewBase = object

TEXT_KEYS = ("code", "name", "issuing_body")
DATE_KEYS = ("valid_from", "valid_until")
RECORD_KEYS = ("field_id", "main_group_id", "department_id")
EDITABLE_KEYS = TEXT_KEYS + DATE_KEYS + RECORD_KEYS


# Bản Ghi Chờ Duyệt: what the administrator reads, edits, confirms, rejects and reopens.
class OnboardingStagedRecordReview(models.Model, OnboardingStagedRecordReviewBase):
    _inherit = MODEL_ONBOARDING_STAGED_RECORD
    _rec_name = "external_key"

    if not TYPE_CHECKING:
        # The values below show the edited value, else the source's; writing one stores it in the edited values.
        # Code of a certificate, testing field or testing method.
        code = fields.Char(string="Code", compute="_compute_values", readonly=False)
        # Name of a testing field, testing method, sample type or test parameter.
        name = fields.Char(string="Name", compute="_compute_values", readonly=False)
        # Body that issued a certificate.
        issuing_body = fields.Char(string="Issuing Body", compute="_compute_values", readonly=False)
        # First valid day of a certificate.
        valid_from = fields.Date(string="Valid From", compute="_compute_values", readonly=False)
        # Last valid day of a certificate.
        valid_until = fields.Date(string="Valid Until", compute="_compute_values", readonly=False)
        # Testing field of a testing method, or the one a certificate gives the methods of its scope that have none.
        field_id = fields.Many2one(
            MODEL_TESTING_FIELD, string="Testing Field", compute="_compute_values", readonly=False
        )
        # Main group of a test parameter.
        main_group_id = fields.Many2one(
            MODEL_PARAMETER_GROUP,
            string="Main Group",
            compute="_compute_values",
            readonly=False,
            domain="[('child_ids', '=', False)]",
        )
        # Department that tests a way of testing in-house.
        department_id = fields.Many2one(
            MODEL_DEPARTMENT,
            string="Department",
            compute="_compute_values",
            readonly=False,
            domain=DEPARTMENT_DOMAIN,
        )
        # The code of the record, else its name.
        display_value = fields.Char(string="Value", compute="_compute_display_value")
        # One "Label: value" line per value the source gave.
        source_summary = fields.Text(string="Source Values Summary", compute="_compute_source_summary")
        # For an update, one "field: current → new" line per value that differs from the matched record.
        changes = fields.Text(string="Changes", compute="_compute_changes")
        # How a suggested match was found, such as '82% similar to "Petrol"'; empty for any other match.
        match_note = fields.Char(string="Why Matched", compute="_compute_match_note")
        # The Laboratory record it matches or became; setting it confirms the match.
        match_ref = fields.Reference(
            selection="_match_selection", string="Match", compute="_compute_match_ref", inverse="_inverse_match_ref"
        )

    @api.model
    def _match_selection(self):
        return [(model, self.env["ir.model"]._get(model).display_name) for model in KIND_MODELS.values()]

    def _value_labels(self) -> dict:
        return {
            "code": self.env._("Code"),
            "name": self.env._("Name"),
            "issuing_body": self.env._("Issuing Body"),
            "valid_from": self.env._("Valid From"),
            "valid_until": self.env._("Valid Until"),
            "field_key": self.env._("Testing Field Key"),
            "parameter_key": self.env._("Parameter Key"),
            "method_key": self.env._("Method Key"),
            "name_vi": self.env._("Vietnamese Name"),
            "sample_type_key": self.env._("Sample Type Key"),
            "test_vi": self.env._("Vietnamese Test Name"),
            "test_name": self.env._("Test Name"),
            "limit": self.env._("Limit"),
        }

    def _derive(self, key, values):
        """The value of an editable key in the form of its field."""
        value = values.get(key) or False
        if key in DATE_KEYS:
            try:
                return fields.Date.to_date(value)
            except ValueError:
                return False
        field = self._fields[key]
        if key in RECORD_KEYS and isinstance(field, fields.Many2one):
            return dynamic_model(self.env, field.comodel_name).browse(value or []).exists()
        return value

    @api.depends("source_values", "edited_values")
    def _compute_values(self):
        for record in self:
            values = record._effective_values()
            for key in EDITABLE_KEYS:
                record[key] = record._derive(key, values)

    def write(self, vals):
        """Store the editable values this save gives in the edited values, and no others, so a value the save does not
        touch keeps its stored form."""
        keys = [key for key in EDITABLE_KEYS if key in vals]
        if not keys:
            return super().write(vals)
        others = {key: value for key, value in vals.items() if key not in keys}
        for record in self:
            edited = dict(record._edited_dict())
            for key in keys:
                stored = self._stored(key, vals[key])
                if stored == (record._source_dict().get(key) or ""):
                    edited.pop(key, None)
                else:
                    edited[key] = stored
            super(OnboardingStagedRecordReview, record).write({**others, "edited_values": edited or False})
        return True

    def _stored(self, key, value):
        """The form a written value takes in the edited values."""
        if key in DATE_KEYS:
            value = fields.Date.to_date(value)
            return value.isoformat() if value else ""
        if key in RECORD_KEYS:
            return value.id if isinstance(value, models.BaseModel) else value or 0
        return value or ""

    @api.depends("source_values", "edited_values")
    def _compute_display_value(self):
        for record in self:
            values = record._effective_values()
            record.display_value = values.get("code") or values.get("name") or False

    @api.depends("source_values", "kind")
    def _compute_source_summary(self):
        labels = self._value_labels()
        for record in self:
            record.source_summary = "\n".join(
                f"{labels[key]}: {record._source_dict().get(key) or ''}" for key in VALUE_KEYS[record._kind()]
            )

    @api.depends("source_values", "edited_values", "record_model", "record_id", "action", "lang")
    def _compute_changes(self):
        labels = self._value_labels()
        for record in self:
            differences = []
            if record.action == ACTION_UPDATE and record.record_id:
                differences = record._differences(record.record_id)
            record.changes = "\n".join(f"{labels[key]}: {current} → {wanted}" for key, current, wanted in differences)

    @api.depends("record_model", "record_id")
    def _compute_match_ref(self):
        for record in self:
            matched = record._matched_record()
            record.match_ref = matched or False

    @api.depends("record_model", "record_id", "match_suggested", "match_score")
    def _compute_match_note(self):
        for record in self:
            matched = record._matched_record() if record.match_suggested else None
            record.match_note = (
                self.env._(
                    '%(score)s%% similar to "%(name)s"',
                    score=round(record.match_score * 100),
                    name=matched.display_name,
                )
                if matched
                else False
            )

    def _inverse_match_ref(self):
        for record in self:
            matched = record.match_ref
            if matched and matched._name != KIND_MODELS[record._kind()]:
                raise ValidationError(
                    self.env._("The match must be a record of the model of the kind %s.", record.kind)
                )
            model, matched_id = (matched._name, matched.id) if matched else (False, 0)
            record.write(
                {
                    "record_model": model,
                    "record_id": matched_id,
                    "match_suggested": False,
                    "action": record._proposed_action(matched_id),
                }
            )

    def _check_to_review(self):
        self._check_permission("edit")
        if self.filtered(lambda record: record.state != STAGED_TO_REVIEW):
            raise UserError(self.env._("Only staged records to review can be rejected or have their match confirmed."))

    def action_confirm_match(self):
        self._check_to_review()
        self.write({"match_suggested": False})

    def _match_targets(self):
        """The records whose suggested match a bulk confirm or clear acts on: the records, and the needs of the scope
        lines among them, that are to review with a suggested match."""
        lines = self.filtered(lambda record: record.kind == KIND_SCOPE_LINE)
        needs = self.browse().union(*(line._unconfirmed_needs() for line in lines))
        return ((self - lines) | needs).filtered(
            lambda record: record.state == STAGED_TO_REVIEW and record.match_suggested
        )

    def action_confirm_matches(self):
        """Confirm the suggested matches of the records, or of the needs of the scope lines among them."""
        self._check_permission("edit")
        self._match_targets().write({"match_suggested": False})

    def action_clear_matches(self):
        """Clear the suggested matches of the records, or of the needs of the scope lines among them, so each proposes
        to create its record."""
        self._check_permission("edit")
        self._match_targets().match_ref = False

    def action_reject(self, reason):
        self._check_to_review()
        self.write(
            {
                "state": STAGED_REJECTED,
                "reject_reason": reason,
                "reviewed_by_id": self.env.user.id,
                "reviewed_at": fields.Datetime.now(),
            }
        )

    def action_reopen(self):
        self._check_permission("edit")
        if self.filtered(lambda record: record.state != STAGED_REJECTED):
            raise UserError(self.env._("Only rejected staged records can be reopened."))
        self.write({"state": STAGED_TO_REVIEW, "reject_reason": False, "reviewed_by_id": False, "reviewed_at": False})
