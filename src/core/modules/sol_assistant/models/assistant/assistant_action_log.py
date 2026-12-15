from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION
from odoo.addons.sol_assistant.services.operations import declared_operations
from odoo.addons.sol_assistant.services.records import kept_records
from odoo.addons.sol_assistant.services.summaries import SUMMARY_FIELDS
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_action as AssistantActionBase
else:
    AssistantActionBase = object


# Thao Tác Của Trợ Lý: the action as the assistant log shows it, in plain words and in the reader's language.
class AssistantAction(models.Model, AssistantActionBase):
    _inherit = MODEL_ASSISTANT_ACTION

    if not TYPE_CHECKING:
        # The title of the conversation it was asked in; its messages are not shown with it.
        conversation_title = fields.Char(string="Conversation Title", related="conversation_id.title")
        # The operation, by its label in the reader's language.
        operation_label = fields.Char(
            string="Operation Label", compute="_compute_operation_label", search="_search_operation_label"
        )
        # The change as it was shown to the person, one line per changed value.
        summary_text = fields.Text(string="Summary Text", compute="_compute_summary_text")
        # The system's confirmation once it was done, or why it was refused or failed, as the person was told.
        result_text = fields.Text(string="Result Text", compute="_compute_result_text")
        # The names of the records it created or changed that the reader may read.
        document_names = fields.Text(string="Document Names", compute="_compute_document_names")

    @api.depends("operation")
    @api.depends_context("lang")
    def _compute_operation_label(self):
        operations = declared_operations()
        for action in self:
            operation = operations.get(action.operation) if action.operation else None
            action.operation_label = operation.label_in(self.env) if operation else action.operation

    @api.depends("operation")
    @api.depends_context("lang")
    def _compute_display_name(self):
        # An action is named by its operation's label, such as on the audit entries it caused.
        for action in self:
            action.display_name = action.operation_label

    def _search_operation_label(self, operator, value):
        if operator not in ("in", "ilike"):
            return NotImplemented
        # An operation without a label is named, and found, by its name.
        found = [
            name
            for name, operation in declared_operations().items()
            if label_matches(operator, value, name, operation.label_in(self.env))
        ]
        return Domain("operation", "in", found)

    @api.depends("summary")
    def _compute_summary_text(self):
        for action in self:
            action.summary_text = summary_text(action.summary)

    @api.depends("result", "confirmation")
    def _compute_result_text(self):
        for action in self:
            result = action.result
            message = result.get("message", "") if isinstance(result, dict) else ""
            action.result_text = action.confirmation or message

    @api.depends("documents")
    def _compute_document_names(self):
        for action in self:
            records = [
                record
                for records in kept_records(self.env, action.documents)
                for record in records.exists()._filtered_access("read")
            ]
            action.document_names = ", ".join(dict.fromkeys(record.display_name for record in records))

    def action_open_audit_entries(self):
        """The entries of what the action changed and of the action itself."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Audit Entries of %s", self.operation_label),
            "res_model": MODEL_AUDIT_ENTRY,
            "view_mode": "list,form",
            "domain": list(
                (Domain("cause_model", "=", self._name) & Domain("cause_id", "=", self.id))
                | (Domain("document_model", "=", self._name) & Domain("document_id", "=", self.id))
            ),
        }


def summary_text(summary):
    """A change as it was shown: the document's name, then each changed value with its value before."""
    if not isinstance(summary, dict):
        return ""
    lines = []
    if document := summary.get("document"):
        lines.append(document.get("name") or "")
    if summary.get("kind") == SUMMARY_FIELDS:
        lines += [
            f"{item.get('field')}: {item.get('before') or '—'} → {item.get('after') or '—'}"
            for item in summary.get("changes") or ()
        ]
    return "\n".join(line for line in lines if line)


def label_matches(operator, value, name, label):
    """Whether an operation's label or name matches a search of its label: a part of it, or one of the values."""
    if operator == "ilike":
        text = str(value).lower()
        return text in label.lower() or text in name
    return label in value or name in value
