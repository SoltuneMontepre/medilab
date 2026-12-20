from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_CHEMICAL,
    MODEL_LEGAL_RECORD_FILE_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_OFFICIAL_TEXT_MIXIN,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_SUBCONTRACTOR,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
    MODEL_TESTING_METHOD_STEP,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_testing_method as TestingMethodBase
else:
    TestingMethodBase = object

ORIGIN_STANDARD = "standard"
ORIGIN_IN_HOUSE = "in_house"


# Phương Pháp Thử
class TestingMethod(models.Model, TestingMethodBase):
    _name = MODEL_TESTING_METHOD
    _inherit = [
        MODEL_PERMISSION_MIXIN,
        MODEL_LOCK_MIXIN,
        MODEL_ARCHIVE_MIXIN,
        MODEL_LEGAL_RECORD_FILE_MIXIN,
        MODEL_OFFICIAL_TEXT_MIXIN,
        MODEL_AUDIT_MIXIN,
    ]
    _description = "Testing Method"
    _rec_name = "code"
    _order = "code"
    _rec_names_search = ("code", "name")
    _permission_actions = ("create", "edit", "archive", "delete")
    _audit_children = ("step_ids", "sampling_requirement_ids")
    # The file is left out of the trail, which notes its replacement by the file's checksum.
    _audit_exclude = ("document_file",)

    if not TYPE_CHECKING:
        # Unique reference of the method: the code of a standard, such as TCVN 6187-1:2009, or of an in-house procedure.
        code = fields.Char(required=True, copy=False, index="trigram")
        # Title of the standard in each language, such as "Water quality — Detection of coliforms".
        name = fields.Char(required=True, translate=True, index="trigram")
        # Whether the method is a published standard, such as TCVN, ISO or AOAC, or the laboratory's own procedure.
        origin = fields.Selection(
            [(ORIGIN_STANDARD, "Standard"), (ORIGIN_IN_HOUSE, "In-house method")],
            required=True,
            default=ORIGIN_STANDARD,
        )
        # The published standard an in-house method refers to, such as TCVN 10912:2015; a standard keeps none.
        reference_standard = fields.Char()
        # True while a standard has neither the address of its official text nor its PDF, or an in-house method has
        # neither a reference standard nor its PDF.
        source_missing = fields.Boolean(string="No Official Text", compute="_compute_source_missing", store=True)
        # The testing field the method belongs to.
        field_id = fields.Many2one(
            MODEL_TESTING_FIELD, required=True, ondelete="restrict", index=True, string="Testing Field"
        )
        # Chemicals the method uses.
        chemical_ids = fields.Many2many(
            MODEL_CHEMICAL,
            "medilab_chemical_method_rel",
            "method_id",
            "chemical_id",
            ondelete="restrict",
            string="Chemicals",
        )
        # Accreditation scope lines that name this method; set from the certificate.
        scope_line_ids = fields.One2many(
            MODEL_ACCREDITATION_SCOPE_LINE, "method_id", readonly=True, string="Accreditation Scope Lines"
        )
        # Accreditation certificates whose scope lines name this method, archived ones included.
        certificate_ids = fields.Many2many(
            MODEL_ACCREDITATION_CERTIFICATE,
            compute="_compute_certificate_ids",
            string="Accreditation Certificates",
        )
        # Subcontractors that test a parameter by this method under their contract.
        subcontractor_ids = fields.Many2many(
            MODEL_SUBCONTRACTOR, compute="_compute_subcontractor_ids", string="Subcontractors"
        )
        # Steps of the procedure, in step number order.
        step_ids = fields.One2many(MODEL_TESTING_METHOD_STEP, "method_id", string="Steps")
        # True once the method has at least one step; a method without steps is warned about wherever it is used.
        has_steps = fields.Boolean(compute="_compute_has_steps", store=True, index=True)
        # Amount, container and preservation the method needs on each sample type.
        sampling_requirement_ids = fields.One2many(
            MODEL_SAMPLING_REQUIREMENT, "method_id", string="Sampling Requirements"
        )
        # False when the method is archived.
        active = fields.Boolean(default=True)

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a testing method must be unique.")

    @api.depends("origin", "official_url", "reference_standard", "document_missing")
    def _compute_source_missing(self):
        for method in self:
            source = method.official_url if method.origin == ORIGIN_STANDARD else method.reference_standard
            method.source_missing = method.document_missing and not source

    @api.depends("step_ids")
    def _compute_has_steps(self):
        for method in self:
            method.has_steps = bool(method.sudo().step_ids)

    @api.depends("scope_line_ids.certificate_id")
    def _compute_certificate_ids(self):
        for method in self:
            method.certificate_ids = method.sudo().scope_line_ids.certificate_id.with_env(self.env)

    def _compute_subcontractor_ids(self):
        ways = self.env[MODEL_PARAMETER_METHOD].sudo().search(
            [("method_id", "in", self.ids), ("subcontractor_id", "!=", False)]
        )
        for method in self:
            subcontractors = ways.filtered(lambda way, method=method: way.method_id == method).subcontractor_id
            method.subcontractor_ids = subcontractors.with_env(self.env)

    def _refuse_certificate_ids(self, vals):
        if {"certificate_ids", "scope_line_ids"} & set(vals):
            raise UserError(self.env._("Link testing methods to accreditation certificates from the certificate."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._refuse_certificate_ids(vals)
        methods = super().create(vals_list)
        methods._clear_standard_references()
        return methods

    def write(self, vals):
        self._refuse_certificate_ids(vals)
        if "step_ids" in vals:
            self._park_reordered_steps(vals["step_ids"])
        result = super().write(vals)
        if {"origin", "reference_standard"} & set(vals):
            self._clear_standard_references()
        return result

    def _park_reordered_steps(self, commands):
        """Move steps whose sequence is being rewritten out of the way so swapping two steps satisfies
        UNIQUE(method_id, sequence) and CHECK(sequence > 0)."""
        step_ids = [
            command[1]
            for command in commands
            if isinstance(command, (list, tuple))
            and len(command) == 3
            and command[0] == 1
            and isinstance(command[2], dict)
            and "sequence" in command[2]
        ]
        if len(step_ids) < 2:
            return
        self.env.flush_all()
        self.env.cr.execute(
            """
            UPDATE medilab_testing_method_step
               SET sequence = 1000000 + id
             WHERE id = ANY(%s)
               AND method_id = ANY(%s)
            """,
            (step_ids, self.ids),
        )
        self.env.invalidate_all()

    def _clear_standard_references(self):
        """A standard is its own reference: the reference standard typed while it was in-house is dropped. It is written
        with full rights, so a role that may create a method but not edit one still saves it."""
        standards = self.filtered(lambda method: method.origin == ORIGIN_STANDARD and bool(method.reference_standard))
        if standards:
            super(TestingMethod, standards.sudo()).write({"reference_standard": False})

    def _close_completed_setup_of_ways(self):
        """Close the setup tasks of the methods' ways that their steps' durations completed."""
        ways = self.env[MODEL_PARAMETER_METHOD].sudo().search([("method_id", "in", self.ids)])
        ways._close_completed_setup()
