from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_assistant.constants.assistant import ACTION_CONTEXT
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_audit_entry as AuditEntryBase
else:
    AuditEntryBase = object

# The sources an action of the assistant replaces: the person's own calls, from a screen or from the phone.
PERSON_SOURCES = ("screen", "api")


# Mục Nhật Ký Hoạt Động: a call made inside an action of the assistant names the action as its cause.
class AuditEntry(models.Model, AuditEntryBase):
    _inherit = MODEL_AUDIT_ENTRY

    if not TYPE_CHECKING:
        # The action of the assistant that acted, when the source is the assistant.
        assistant_action_id = fields.Many2one(
            MODEL_ASSISTANT_ACTION,
            string="Assistant Action",
            compute="_compute_assistant_action_id",
            search="_search_assistant_action_id",
        )

    @api.depends("cause_model", "cause_id")
    def _compute_assistant_action_id(self):
        for entry in self:
            entry.assistant_action_id = entry.cause_id if entry.cause_model == MODEL_ASSISTANT_ACTION else False

    def _search_assistant_action_id(self, operator, value):
        if operator == "ilike":
            # sudo: finds the actions by their operation's label; the entries found are still read as the reader.
            value = list(self.env[MODEL_ASSISTANT_ACTION].sudo()._search([("operation_label", "ilike", value)]))
        elif operator != "in":
            return NotImplemented
        ids = [action_id for action_id in value if action_id]
        return Domain("cause_model", "=", MODEL_ASSISTANT_ACTION) & Domain("cause_id", "in", ids)

    @api.model
    def _origin_values(self):
        values = super()._origin_values()
        action_id = self.env.context.get(ACTION_CONTEXT)
        if action_id and values["source"] in PERSON_SOURCES:
            return {**values, "source": "assistant", "cause_model": MODEL_ASSISTANT_ACTION, "cause_id": action_id}
        return values
