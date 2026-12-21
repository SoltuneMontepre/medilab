from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    ACTION_LINK,
    ACTION_UPDATE,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    STAGED_TO_REVIEW,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_record as OnboardingStagedRecordTriageBase
else:
    OnboardingStagedRecordTriageBase = object

ATTENTION_INPUT = "input"
ATTENTION_MATCH = "match"
ATTENTION_READY = "ready"


# Bản Ghi Chờ Duyệt: what a record to review waits for, and what accepting it does.
class OnboardingStagedRecordTriage(models.Model, OnboardingStagedRecordTriageBase):
    _inherit = MODEL_ONBOARDING_STAGED_RECORD

    if not TYPE_CHECKING:
        # What a record to review waits for, in the order the list shows the groups; empty once it is not to review.
        attention = fields.Selection(
            [
                (ATTENTION_INPUT, "Needs Your Input"),
                (ATTENTION_MATCH, "Matches to Confirm"),
                (ATTENTION_READY, "Ready to Accept"),
            ],
            string="Needs",
            compute="_compute_attention",
            store=True,
        )
        # Why a record to review is not ready: the message of its refused accept, else how its match was found.
        attention_note = fields.Char(string="Needs You", compute="_compute_attention_note")
        # What accepting does, such as 'Update "Petrol"'.
        proposal = fields.Char(string="Accepting Will", compute="_compute_proposal")

    @api.depends(
        "state",
        "kind",
        "error",
        "match_suggested",
        "scope_line_complete",
        "parameter_record_ids.state",
        "parameter_record_ids.match_suggested",
    )
    def _compute_attention(self):
        for record in self:
            line = record.kind == KIND_SCOPE_LINE
            if record.state != STAGED_TO_REVIEW:
                record.attention = False
            elif record.match_suggested or (line and record._unconfirmed_needs()):
                record.attention = ATTENTION_MATCH
            elif record.error or (line and not record.scope_line_complete):
                record.attention = ATTENTION_INPUT
            else:
                record.attention = ATTENTION_READY

    @api.depends("attention", "error", "match_note")
    def _compute_attention_note(self):
        for record in self:
            record.attention_note = (record.error or record.match_note) if record.attention else False

    @api.depends("action", "record_model", "record_id")
    def _compute_proposal(self):
        for record in self:
            matched = record._matched_record()
            if matched and record.action == ACTION_UPDATE:
                record.proposal = self.env._('Update "%(name)s"', name=matched.display_name)
            elif matched and record.action == ACTION_LINK:
                record.proposal = self.env._('Link to "%(name)s"', name=matched.display_name)
            else:
                record.proposal = self.env._("Create new")

    def write(self, vals):
        result = super().write(vals)
        if "match_suggested" in vals and KIND_SAMPLE_TYPE in self.mapped("kind"):
            # A scope line names its sample type by key, which no dependency follows.
            lines = self.search([("kind", "=", KIND_SCOPE_LINE), ("state", "=", STAGED_TO_REVIEW)])
            self.env.add_to_compute(self._fields["attention"], lines)
        return result
