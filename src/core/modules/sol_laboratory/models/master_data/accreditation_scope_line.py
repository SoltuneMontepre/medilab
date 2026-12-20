from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.sol_laboratory.constants.catalog import CERTIFICATE_KINDS, KIND_ACCREDITATION
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_AUDIT_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_METHOD,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_accreditation_scope_line as AccreditationScopeLineBase
else:
    AccreditationScopeLineBase = object


# Dòng Phạm Vi
class AccreditationScopeLine(models.Model, AccreditationScopeLineBase):
    _name = MODEL_ACCREDITATION_SCOPE_LINE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Scope Line"
    _order = "certificate_id, id"
    _permission_actions = ("create", "edit", "delete")

    if not TYPE_CHECKING:
        # The certificate whose scope the line belongs to.
        certificate_id = fields.Many2one(
            MODEL_ACCREDITATION_CERTIFICATE,
            required=True,
            ondelete="cascade",
            index=True,
            string="Accreditation, Registration or Designation",
        )
        # The testing method the line covers.
        method_id = fields.Many2one(
            MODEL_TESTING_METHOD, required=True, ondelete="restrict", index=True, string="Testing Method"
        )
        # Parameters the line covers with its method.
        parameter_ids = fields.Many2many(
            MODEL_TEST_PARAMETER,
            "medilab_accreditation_scope_line_parameter_rel",
            "line_id",
            "parameter_id",
            ondelete="restrict",
            string="Parameters",
        )
        # Sample types the line covers with its method; their narrower types are covered too.
        sample_type_ids = fields.Many2many(
            MODEL_SAMPLE_TYPE,
            "medilab_accreditation_scope_line_sample_type_rel",
            "line_id",
            "sample_type_id",
            ondelete="restrict",
            string="Sample Types",
        )
        # True while the line names no parameter or no sample type, so it covers nothing until an administrator
        # completes it, as the method-only lines of earlier certificates and registrations do.
        to_confirm = fields.Boolean(string="To Confirm", compute="_compute_to_confirm", store=True, index=True)
        # The warning shown on a line to confirm; empty on a complete line.
        confirm_warning = fields.Char(string="Warning", compute="_compute_confirm_warning")

    @api.depends("certificate_id.code", "method_id.code")
    def _compute_display_name(self):
        for line in self:
            line.display_name = f"{line.certificate_id.code or ''} – {line.method_id.code or ''}"

    @api.depends("parameter_ids", "sample_type_ids")
    def _compute_to_confirm(self):
        for line in self:
            line.to_confirm = not line.parameter_ids or not line.sample_type_ids

    @api.depends("to_confirm")
    def _compute_confirm_warning(self):
        for line in self:
            line.confirm_warning = line.to_confirm and self.env._("Missing parameter or sample type")

    @api.constrains("method_id", "parameter_ids", "sample_type_ids")
    def _check_scope(self):
        for line in self:
            if not line.parameter_ids or not line.sample_type_ids:
                raise ValidationError(
                    self.env._(
                        "The scope line of %(method)s on %(certificate)s needs at least one parameter and one sample "
                        "type.",
                        method=line.method_id.code,
                        certificate=line.certificate_id.code,
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        self.env[MODEL_ACCREDITATION_CERTIFICATE]._recompute_accreditation(lines.method_id)
        return lines

    def write(self, vals):
        methods = self.method_id
        result = super().write(vals)
        self.env[MODEL_ACCREDITATION_CERTIFICATE]._recompute_accreditation(methods | self.method_id)
        return result

    def unlink(self):
        methods = self.method_id
        result = super().unlink()
        self.env[MODEL_ACCREDITATION_CERTIFICATE]._recompute_accreditation(methods)
        return result

    @api.model
    def _covered(self, keys, today=None, kinds=(KIND_ACCREDITATION,)):
        """Return the (method id, parameter id, sample type id) keys that a line of an active certificate of the kinds
        valid on today covers: its method, one of its parameters and the sample type or one of its ancestors."""
        return set(self._covering_certificates(keys, today, kinds=kinds))

    @api.model
    def _marks(self, keys, day, any_day=False):
        """Map each of the (method id, parameter id, sample type id) keys to the report marks of the records valid on
        the day whose lines cover it, joined by spaces; keys without a mark are left out. With ``any_day``, the records
        count whatever their validity dates."""
        all_kinds = [kind for kind, _label in CERTIFICATE_KINDS]
        covering = self._covering_certificates(keys, day, kinds=all_kinds, any_day=any_day)
        marks = {}
        for key, certificates in covering.items():
            own = " ".join(dict.fromkeys(mark for mark in certificates.sorted("code").mapped("report_mark") if mark))
            if own:
                marks[key] = own
        return marks

    @api.model
    def _covering_certificates(self, keys, today=None, lapsed=False, kinds=(KIND_ACCREDITATION,), any_day=False):
        """Map each of the (method id, parameter id, sample type id) keys that a line of an active certificate of the
        kinds valid on today covers to those certificates; keys no line covers are left out. With ``lapsed``, the
        certificates are instead those marked Renewal Pending whose last valid day has passed; with ``any_day``, those
        of any validity dates."""
        keys = {key for key in keys if all(key)}
        if not keys:
            return {}
        today = today or self.env[MODEL_ACCREDITATION_CERTIFICATE]._laboratory_today()
        if any_day:
            validity = []
        elif lapsed:
            validity = [
                ("certificate_id.kind", "=", KIND_ACCREDITATION),
                ("certificate_id.renewal_pending", "=", True),
                ("certificate_id.valid_until", "<", today),
            ]
        else:
            validity = [
                "|",
                ("certificate_id.valid_from", "=", False),
                ("certificate_id.valid_from", "<=", today),
                "|",
                ("certificate_id.valid_until", "=", False),
                ("certificate_id.valid_until", ">=", today),
            ]
        lines = self.sudo().search(
            [
                ("method_id", "in", list({method_id for method_id, _, _ in keys})),
                ("certificate_id.active", "=", True),
                ("certificate_id.kind", "in", list(kinds)),
                *validity,
            ]
        )
        scope = {}
        for line in lines:
            scope.setdefault(line.method_id.id, []).append(
                (set(line.parameter_ids.ids), set(line.sample_type_ids.ids), line.certificate_id)
            )
        sample_types = (
            self.env[MODEL_SAMPLE_TYPE]
            .sudo()
            .with_context(active_test=False)
            .browse({sample_type_id for _, _, sample_type_id in keys})
        )
        ancestors = {
            sample_type.id: {int(part) for part in (sample_type.parent_path or "").split("/") if part}
            | {sample_type.id}
            for sample_type in sample_types
        }
        covering = {}
        for key in keys:
            certificates = self.env[MODEL_ACCREDITATION_CERTIFICATE].sudo()
            for parameter_ids, sample_type_ids, certificate in scope.get(key[0], ()):
                if key[1] in parameter_ids and ancestors.get(key[2], set()) & sample_type_ids:
                    certificates |= certificate
            if certificates:
                covering[key] = certificates
        return covering
