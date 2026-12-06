import re
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL, format_date, format_datetime

from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_CHANGE, MODEL_AUDIT_ENTRY, MODEL_AUDIT_MIXIN
from odoo.addons.sol_laboratory.models.mixins.audit_mixin import MASK, mask_text
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_audit_change as AuditChangeBase
else:
    AuditChangeBase = object

NO_VALUE = "—"
# The id a relation's value keeps after each record's name, such as " (#2)" in "Chemistry (#2)".
RECORD_ID = re.compile(r" \(#\d+\)(?=, |$)")


# Thay Đổi Dữ Liệu
class AuditChange(models.Model, AuditChangeBase):
    _name = MODEL_AUDIT_CHANGE
    _description = "Audit Change"
    _order = "entry_id, id"

    if not TYPE_CHECKING:
        # The audit entry the change belongs to.
        entry_id = fields.Many2one(MODEL_AUDIT_ENTRY, required=True, readonly=True, ondelete="restrict", index=True)
        # Technical name of the field changed.
        field_name = fields.Char(required=True, readonly=True)
        # Value before the change, as text.
        old_value = fields.Text(readonly=True)
        # Value after the change, as text.
        new_value = fields.Text(readonly=True)
        # Label of the field changed, in the reader's language.
        field_label = fields.Char(string="Field", compute="_compute_field_label")
        # Value before the change as the reader reads it: in their language, format and time zone.
        old_text = fields.Char(string="Before", compute="_compute_value_texts")
        # Value after the change as the reader reads it.
        new_text = fields.Char(string="After", compute="_compute_value_texts")

    def _changed_field(self):
        """The field the change is of, or None when its model or field is gone."""
        self.ensure_one()
        model = self.entry_id.document_model
        return dynamic_model(self.env, model)._fields.get(self.field_name or "") if model in self.env else None

    @api.depends("entry_id.document_model", "field_name")
    def _compute_field_label(self):
        for change in self:
            field = change._changed_field()
            change.field_label = field._description_string(self.env) if field else change.field_name

    @api.depends("entry_id.document_model", "field_name", "old_value", "new_value")
    @api.depends_context("lang", "tz")
    def _compute_value_texts(self):
        for change in self:
            field = change._changed_field()
            change.old_text = change._shown(field, change.old_value)
            change.new_text = change._shown(field, change.new_value)

    def _shown(self, field, text):
        """A value kept as text, as the reader reads it: a selection by its label, a yes or no, a date and time in their
        format and time zone, a record by its name. A masked value, or one of a field that is gone, stays as kept."""
        if not text or field is None or text.startswith(MASK):
            return text or False
        if field.type == "boolean":
            return self.env._("Yes") if text == "True" else self.env._("No")
        if text == "False":
            return False
        if field.type == "selection":
            return dict(field._description_selection(self.env)).get(text, text)
        if field.type == "datetime":
            return format_datetime(self.env, text, tz=self._reader_zone(), dt_format="short")
        if field.type == "date":
            return format_date(self.env, text)
        if field.type in ("many2one", "many2many"):
            return RECORD_ID.sub("", text)
        return text

    def _reader_zone(self):
        """The reader's time zone, or the company's for a reader without one."""
        return self.env.context.get("tz") or self.env.user.tz or self.env.company.partner_id.tz or "UTC"

    @api.depends("field_label", "old_text", "new_text")
    @api.depends_context("lang", "tz")
    def _compute_display_name(self):
        for change in self:
            change.display_name = f"{change.field_label}: {change.old_text or NO_VALUE} → {change.new_text or NO_VALUE}"

    def write(self, vals):
        self._refuse_change()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_audit_change(self):
        if not self.env[MODEL_AUDIT_ENTRY]._removed_by_cleanup():
            raise UserError(self.env._("Audit changes cannot be deleted."))

    def _refuse_change(self):
        raise UserError(self.env._("Audit changes cannot be changed."))

    @api.model
    def _mask_recorded_values(self):
        """Mask the values recorded before their field was masked, as the field is masked now. Changes refuse every
        write, so the upgrade that masks them writes the table directly."""
        entries = self.env[MODEL_AUDIT_ENTRY]
        tables = {"change": SQL.identifier(self._table), "entry": SQL.identifier(entries._table)}
        self.env.cr.execute(
            SQL(
                "SELECT DISTINCT entry.document_model, change.field_name "
                "FROM %(change)s change JOIN %(entry)s entry ON entry.id = change.entry_id",
                **tables,
            )
        )
        mixin = type(self.env[MODEL_AUDIT_MIXIN])
        for model_name, field_name in self.env.cr.fetchall():
            documents = self.env.get(model_name)
            if not isinstance(documents, mixin) or field_name not in documents._fields:
                continue
            kind = documents._audit_mask(field_name)
            if not kind:
                continue
            field_type = documents._fields[field_name].type
            self.env.cr.execute(
                SQL(
                    "SELECT change.id, change.old_value, change.new_value "
                    "FROM %(change)s change JOIN %(entry)s entry ON entry.id = change.entry_id "
                    "WHERE entry.document_model = %(model)s AND change.field_name = %(field)s",
                    model=model_name,
                    field=field_name,
                    **tables,
                )
            )
            for change_id, old, new in self.env.cr.fetchall():
                masked = (mask_text(kind, field_type, old), mask_text(kind, field_type, new))
                if masked != (old, new):
                    self.env.cr.execute(
                        SQL(
                            "UPDATE %(change)s SET old_value = %(old)s, new_value = %(new)s WHERE id = %(id)s",
                            change=tables["change"],
                            old=masked[0],
                            new=masked[1],
                            id=change_id,
                        )
                    )
