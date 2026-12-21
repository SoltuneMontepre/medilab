from datetime import datetime
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.catalog import CERTIFICATE_KINDS, KIND_ACCREDITATION, LOCKING_KINDS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_CERTIFICATE_IMPORT,
    MODEL_ACCREDITATION_RISK_ASSESSMENT,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_LEGAL_RECORD_FILE_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_OFFICIAL_TEXT_MIXIN,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REPORT,
    MODEL_TESTING_METHOD,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_accreditation_certificate as AccreditationCertificateBase
else:
    AccreditationCertificateBase = object

# Fields that change what a certificate accredits or locks, besides its scope lines.
VALIDITY_FIELDS = {"valid_from", "valid_until", "active", "renewal_pending", "kind"}

STATUS_UPCOMING = "upcoming"
STATUS_IN_FORCE = "in_force"
STATUS_RENEWAL_PENDING = "renewal_pending"
STATUS_EXPIRED = "expired"


# Công Nhận, Đăng Ký Và Chỉ Định
class AccreditationCertificate(models.Model, AccreditationCertificateBase):
    _name = MODEL_ACCREDITATION_CERTIFICATE
    _inherit = [
        MODEL_PERMISSION_MIXIN,
        MODEL_LOCK_MIXIN,
        MODEL_ARCHIVE_MIXIN,
        MODEL_LEGAL_RECORD_FILE_MIXIN,
        MODEL_OFFICIAL_TEXT_MIXIN,
        MODEL_AUDIT_MIXIN,
    ]
    # The file is left out of the trail, which notes its replacement by the file's checksum.
    _audit_exclude = ("document_file",)
    _description = "Accreditation, Registration or Designation"
    _order = "kind, code"
    _rec_name = "code"
    _rec_names_search = ("code", "name", "issuing_body")
    _permission_actions = ("create", "edit", "archive", "delete")
    _audit_children = ("scope_line_ids",)

    if not TYPE_CHECKING:
        # Number of the certificate, registration or decision, such as VILAS 123.
        code = fields.Char(required=True, copy=False, index="trigram")
        # Name of the record in each language, such as the title of the registration; the number stands for it when empty.
        name = fields.Char(translate=True, index="trigram")
        # What the record is; the kind decides whether its scope locks tests and marks them accredited.
        kind = fields.Selection(CERTIFICATE_KINDS, required=True, default=KIND_ACCREDITATION, index=True)
        # The body or ministry that issued the certificate, registration or designation.
        issuing_body = fields.Char()
        # Mark printed after the name of each parameter a valid scope line of the record covers, such as (*).
        report_mark = fields.Char()
        # First day the certificate is valid; empty means valid from any date.
        valid_from = fields.Date()
        # Last day the certificate is valid; empty means valid until any date.
        valid_until = fields.Date()
        # Lines of the scope, each with a testing method, its parameters and its sample types.
        scope_line_ids = fields.One2many(MODEL_ACCREDITATION_SCOPE_LINE, "certificate_id", string="Scope")
        # Testing methods the scope lines name.
        method_ids = fields.Many2many(
            MODEL_TESTING_METHOD,
            compute="_compute_method_ids",
            search="_search_method_ids",
            string="Testing Methods",
        )
        # False when the certificate is archived.
        active = fields.Boolean(default=True)
        # True while the certificate's last valid day has passed and its renewal is under way: its open tests are not
        # locked and the reports of results entered meanwhile are held until a risk assessment of the lapse is approved.
        renewal_pending = fields.Boolean(copy=False)
        # Risk assessments of the certificate's lapses.
        risk_assessment_ids = fields.One2many(MODEL_ACCREDITATION_RISK_ASSESSMENT, "lapsed_certificate_id")
        # True while the certificate is marked Renewal Pending and its last valid day has passed.
        lapsed = fields.Boolean(compute="_compute_lapsed")
        # Where the certificate stands today: not yet in force, in force, marked Renewal Pending, or expired.
        status = fields.Selection(
            [
                (STATUS_UPCOMING, "Not Yet in Force"),
                (STATUS_IN_FORCE, "In Force"),
                (STATUS_RENEWAL_PENDING, "Renewal Pending"),
                (STATUS_EXPIRED, "Expired"),
            ],
            compute="_compute_status",
        )
        # Number of scope lines of the certificate.
        scope_line_count = fields.Integer(compute="_compute_scope_summary", string="Scope Lines")
        # Number of distinct testing methods the scope lines name.
        scope_method_count = fields.Integer(compute="_compute_scope_summary", string="Methods")
        # Number of distinct parameters the scope lines accredit.
        scope_parameter_count = fields.Integer(compute="_compute_scope_summary", string="Parameters")
        # Number of distinct sample types the scope lines accredit.
        scope_sample_type_count = fields.Integer(compute="_compute_scope_summary", string="Sample Types")

    _code_unique = models.Constraint(
        "UNIQUE(code)", "The number of an accreditation, registration or designation must be unique."
    )

    @api.depends("code", "name")
    def _compute_display_name(self):
        for certificate in self:
            certificate.display_name = " – ".join(part for part in (certificate.code, certificate.name) if part)

    @api.depends("scope_line_ids.method_id", "scope_line_ids.parameter_ids", "scope_line_ids.sample_type_ids")
    def _compute_scope_summary(self):
        for certificate in self:
            lines = certificate.scope_line_ids
            certificate.scope_line_count = len(lines)
            certificate.scope_method_count = len(lines.method_id)
            certificate.scope_parameter_count = len(lines.parameter_ids)
            certificate.scope_sample_type_count = len(lines.sample_type_ids)

    @api.depends("renewal_pending", "valid_until", "active")
    def _compute_lapsed(self):
        today = self._laboratory_today()
        for certificate in self:
            certificate.lapsed = certificate._lapsed_on(today)

    @api.depends("renewal_pending", "valid_from", "valid_until")
    def _compute_status(self):
        today = self._laboratory_today()
        for certificate in self:
            if certificate.renewal_pending:
                certificate.status = STATUS_RENEWAL_PENDING
            elif certificate.valid_until and certificate.valid_until < today:
                certificate.status = STATUS_EXPIRED
            elif certificate.valid_from and certificate.valid_from > today:
                certificate.status = STATUS_UPCOMING
            else:
                certificate.status = STATUS_IN_FORCE

    def action_mark_renewal_pending(self):
        self.write({"renewal_pending": True})

    def action_clear_renewal_pending(self):
        self.write({"renewal_pending": False})

    def _lapsed_on(self, today):
        """Whether the accreditation's renewal is pending on that day: active, marked, and past its last valid day."""
        self.ensure_one()
        return bool(
            self.kind == KIND_ACCREDITATION
            and self.active
            and self.renewal_pending
            and self.valid_until
            and self.valid_until < today
        )

    def _lapse_closed_at(self):
        """When quality assurance last approved a risk assessment of the certificate's lapse; False if never."""
        self.ensure_one()
        approved = self.sudo().risk_assessment_ids.filtered(lambda assessment: assessment.status == "approved")
        return max(approved.mapped("approved_at"), default=False)

    def _held_reports(self):
        """The reports the certificate's lapse holds from their customers: those with a result entered during the lapse
        that no risk assessment approved since closes."""
        self.ensure_one()
        reports = self.env[MODEL_TEST_REPORT].sudo().search([("withheld_for_accreditation", "=", True)])
        return reports.filtered(lambda report: self in report._holding_certificates())

    @api.depends("scope_line_ids.method_id")
    def _compute_method_ids(self):
        for certificate in self:
            certificate.method_ids = certificate.scope_line_ids.method_id

    def _search_method_ids(self, operator, value):
        return Domain("scope_line_ids.method_id", operator, value)

    @api.constrains("valid_from", "valid_until")
    def _check_validity_dates(self):
        for certificate in self:
            if certificate.valid_from and certificate.valid_until and certificate.valid_from > certificate.valid_until:
                raise ValidationError(
                    self.env._(
                        "The first valid day of certificate %s cannot be after its last valid day.",
                        certificate.code,
                    )
                )

    @api.model
    def _laboratory_today(self):
        return datetime.now(ZoneInfo(self.env.company.tz or "UTC")).date()

    @api.model
    def _recompute_accreditation(self, methods):
        """Work out again whether the ways of testing that use the methods are accredited on their sample types, and
        their sample tests still open."""
        methods = methods.exists()
        if not methods:
            return
        applicabilities = (
            self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE]
            .sudo()
            .with_context(active_test=False)
            .search([("parameter_method_id.method_id", "in", methods.ids)])
        )
        applicabilities._recompute_is_accredited()
        self.env[MODEL_SAMPLE_TEST]._refresh_accreditation_of_methods(methods)

    @api.model
    def _laboratory_has_certificate(self, kinds=LOCKING_KINDS):
        """Whether the laboratory recorded a record of one of the kinds, archived ones included. Until it records one
        whose scope locks, nothing is locked as outside its scope."""
        domain = Domain("kind", "in", list(kinds))
        return bool(self.sudo().with_context(active_test=False).search_count(domain, limit=1))

    @api.model_create_multi
    def create(self, vals_list):
        locking = self._laboratory_has_certificate()
        certificates = super().create(vals_list)
        if locking != self._laboratory_has_certificate():
            self.env[MODEL_SAMPLE_TEST]._refresh_open_tests()
        return certificates

    def write(self, vals):
        locking = "kind" in vals and self._laboratory_has_certificate()
        result = super().write(vals)
        if VALIDITY_FIELDS & set(vals):
            self._recompute_accreditation(self.scope_line_ids.method_id)
        if "kind" in vals and locking != self._laboratory_has_certificate():
            self.env[MODEL_SAMPLE_TEST]._refresh_open_tests()
        return result

    def unlink(self):
        methods = self.scope_line_ids.method_id
        locking = self._laboratory_has_certificate()
        result = super().unlink()
        self._recompute_accreditation(methods)
        if locking != self._laboratory_has_certificate():
            self.env[MODEL_SAMPLE_TEST]._refresh_open_tests()
        return result

    def action_import_scope(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Import Scope Lines"),
            "res_model": MODEL_ACCREDITATION_CERTIFICATE_IMPORT,
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_certificate_id": self.id,
                "default_lang": self.env.lang,
            },
        }
