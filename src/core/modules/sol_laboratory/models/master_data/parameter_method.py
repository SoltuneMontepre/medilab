from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_list

from odoo.addons.base.models.ir_model import MODULE_UNINSTALL_FLAG
from odoo.addons.sol_laboratory.constants.catalog import (
    DEFAULTS_CHECKED,
    DEFAULTS_CHECKED_BY_PARAMETER,
    WAY_BY_METHOD,
)
from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ARCHIVE_MIXIN,
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_SUBCONTRACTOR,
    MODEL_TEST_PARAMETER,
    MODEL_TEST_RESULT,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.constants.results import NATURE_QUANTITATIVE, RESULT_NATURES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_parameter_method as ParameterMethodBase
else:
    ParameterMethodBase = object


# Cách Thử
class ParameterMethod(models.Model, ParameterMethodBase):
    _name = MODEL_PARAMETER_METHOD
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_ARCHIVE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Way of Testing"
    _order = "parameter_id, id"
    _rec_names_search = ("parameter_id", "method_id")
    # Ways of testing are archived, never deleted, so they have no delete permission.
    _permission_actions = ("create", "edit", "archive")

    if not TYPE_CHECKING:
        # The parameter being tested.
        parameter_id = fields.Many2one(MODEL_TEST_PARAMETER, required=True, ondelete="restrict")
        # The method used to test it.
        method_id = fields.Many2one(
            MODEL_TESTING_METHOD, required=True, ondelete="restrict", index=True, string="Testing Method"
        )
        # True when the method has at least one step.
        method_has_steps = fields.Boolean(related="method_id.has_steps")
        # The subcontractor that tests it under its contract; empty when the laboratory tests it in-house. Only an active
        # subcontractor is offered, also where the list disables the active test to show archived ways of testing.
        subcontractor_id = fields.Many2one(
            MODEL_SUBCONTRACTOR, ondelete="restrict", index=True, domain=[("active", "=", True)]
        )
        # The department that tests it in-house; empty when a subcontractor tests it.
        department_id = fields.Many2one(MODEL_DEPARTMENT, ondelete="restrict", index=True, domain=DEPARTMENT_DOMAIN)
        # True when its results may be negative, such as a redox potential or a temperature in °C.
        allows_negative = fields.Boolean(string="Negative Results")
        # Whether its results are numbers, entered as a measured value, below the LOQ or not detected, or descriptions,
        # such as a colour or an odour; locked once a result uses the way.
        result_nature = fields.Selection(
            RESULT_NATURES, string="Result Type", required=True, default=NATURE_QUANTITATIVE
        )
        # Minutes a booking of the way takes when its method is linked to no machine, covering preparation, measurement
        # and time to repeat a failed measurement; empty when a machine link gives it. It follows the total of its
        # method's steps and can be adjusted. An in-house way whose method has no machine cannot be booked without it.
        duration_minutes = fields.Integer(
            string="Duration (minutes)", compute="_compute_duration_minutes", store=True, readonly=False
        )
        # Standard turnaround: the working days results take from sample receipt; for a subcontracted way it covers
        # transport and the subcontractor's processing, and a dispatch's expected return is counted from it. A
        # quotation with a way without it cannot be sent.
        turnaround_days = fields.Integer(string="Turnaround (working days)")
        # Samples one interval of a tester holds for bookings of the way when its method is linked to no machine.
        capacity = fields.Integer(required=True, default=1)
        # The sample types the way applies to, with the unit, detection limits and default on each.
        applicability_ids = fields.One2many(
            MODEL_PARAMETER_METHOD_SAMPLE_TYPE, "parameter_method_id", string="Sample Types"
        )
        # False when this way of testing is archived.
        active = fields.Boolean(default=True)

    _parameter_method_unique = models.UniqueIndex(
        "(parameter_id, method_id, COALESCE(subcontractor_id, 0)) WHERE active",
        "The parameter is already tested with this method by the same laboratory.",
    )
    _duration_not_negative = models.Constraint("CHECK(duration_minutes >= 0)", "A duration cannot be negative.")

    @api.depends("method_id.step_ids.duration_minutes")
    def _compute_duration_minutes(self):
        # A method without steps leaves the duration as it was entered.
        for way in self:
            steps = way.method_id.step_ids
            if steps:
                way.duration_minutes = sum(steps.mapped("duration_minutes"))

    _turnaround_not_negative = models.Constraint("CHECK(turnaround_days >= 0)", "A turnaround cannot be negative.")
    _capacity_positive = models.Constraint("CHECK(capacity >= 1)", "A way of testing holds at least one sample.")

    @api.depends("parameter_id", "method_id", "subcontractor_id")
    @api.depends_context(WAY_BY_METHOD, "lang")
    def _compute_display_name(self):
        by_method = self.env.context.get(WAY_BY_METHOD)
        for pair in self:
            name = f"{pair.parameter_id.name} – {pair.method_id.code}"
            pair.display_name = (
                f"{name} ({pair.subcontractor_id.name})" if pair.subcontractor_id and not by_method else name
            )

    @api.constrains("department_id", "subcontractor_id")
    def _check_tester(self):
        for pair in self:
            if pair.department_id and pair.subcontractor_id:
                raise ValidationError(
                    self.env._(
                        "%s is tested either in-house by a department or by a subcontractor, not both.",
                        pair.display_name,
                    )
                )
            if not pair.department_id and not pair.subcontractor_id:
                raise ValidationError(
                    self.env._("%s needs the department that tests it, or a subcontractor.", pair.display_name)
                )

    @api.constrains("subcontractor_id")
    def _check_subcontractor_can_be_chosen(self):
        # Runs when a subcontractor is chosen, so a pair keeps its subcontractor after it is archived.
        for pair in self.filtered("subcontractor_id"):
            subcontractor = pair.subcontractor_id
            if not subcontractor.active:
                raise ValidationError(self.env._("%s is archived and cannot be chosen.", subcontractor.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        pairs = super().create(vals_list)
        # The constraint runs only for the fields written, so a create that leaves out both testers would skip it.
        pairs._check_tester()
        return pairs

    def write(self, vals):
        # Removing a line from its parameter, as the parameter's unlink and clear commands do, would delete it.
        if "parameter_id" in vals and not vals["parameter_id"]:
            raise UserError(self._never_deleted_message())
        # Saved from the parameter, another way may become the default in the same save, so the parameter checks it.
        if vals.get("active") is False and self.env.context.get(DEFAULTS_CHECKED_BY_PARAMETER) is not DEFAULTS_CHECKED:
            self._refuse_archiving_defaults()
        if "result_nature" in vals:
            self._refuse_nature_change(vals["result_nature"])
        result = super().write(vals)
        if "active" in vals:
            # The unique index only counts active ways, so an archived way must be saved before a replacement is; a
            # search through the sample types a parameter is offered on does not recompute them first.
            self.flush_recordset(["active"])
            self.parameter_id.flush_recordset(["sample_type_ids"])
        if vals.get("active") and self.env.context.get(DEFAULTS_CHECKED_BY_PARAMETER) is not DEFAULTS_CHECKED:
            # A restored way never becomes a default, so its sample types must already have another one.
            self.parameter_id._check_defaults(self.applicability_ids.sample_type_id)
        if {"method_id", "subcontractor_id"} & set(vals):
            self.env[MODEL_SAMPLE_TEST].sudo().search(
                [("parameter_method_id", "in", self.ids)]
            )._refresh_accreditation()
        return result

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        # Uninstalling a module deletes the ways of testing it shipped, such as demo data. The flag is set for that.
        if not self.env.context.get(MODULE_UNINSTALL_FLAG):
            raise UserError(self._never_deleted_message())

    def _never_deleted_message(self):
        return self.env._(
            "Ways of testing are archived, never deleted: %s. Archive them with their Active toggle instead.",
            format_list(self.env, self.mapped("display_name")),
        )

    def _refuse_nature_change(self, nature):
        # Results are entered by the way's type, so it changes only while no result uses the way.
        results = self.env[MODEL_TEST_RESULT].sudo()
        used = self.filtered(
            lambda way: (
                way.result_nature != nature
                and bool(results.search_count([("parameter_method_id", "=", way.id)], limit=1))
            )
        )
        if used:
            raise UserError(
                self.env._(
                    "Results use %s, so whether its results are numbers or descriptions is locked.",
                    format_list(self.env, used.mapped("display_name")),
                )
            )

    def _refuse_archiving_defaults(self):
        defaults = self.applicability_ids.filtered("is_default")
        if defaults:
            raise UserError(
                self.env._(
                    "Choose another default way of testing, or stop offering the parameter on the sample type, before "
                    "archiving the default: %s.",
                    format_list(self.env, defaults.mapped("display_name")),
                )
            )

    def action_edit_subcontracted(self):
        """Open the way in a dialog from its subcontractor's Parameters tab, with the subcontractor kept, so the way is
        saved on its own and needs no right on the subcontractor."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.display_name,
            "res_model": MODEL_PARAMETER_METHOD,
            "res_id": self.id,
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_subcontractor_id": self.subcontractor_id.id},
        }

    def _applicability(self, sample_type):
        """The way's unit, detection limits and decimals on the sample type; empty when it does not apply to it."""
        self.ensure_one()
        return self.applicability_ids.filtered(lambda applicability: applicability.sample_type_id == sample_type)

    def _performed_by(self, partner):
        """True when the way's subcontractor is the partner's company, such as a customer that also tests for the
        laboratory."""
        self.ensure_one()
        company = self.subcontractor_id.partner_id.commercial_partner_id
        return bool(company and company == partner.commercial_partner_id)

    def _unavailable_reason(self):
        """Why the way cannot be offered now, or False when it can: its subcontractor is archived, or no machine of its
        method is usable. A customer reading ways by their method is not told which subcontractor cannot test it."""
        self.ensure_one()
        subcontractor = self.subcontractor_id
        if subcontractor and not subcontractor.active:
            if self.env.context.get(WAY_BY_METHOD):
                return self.env._("It cannot be tested now.")
            return self.env._("%s is archived.", subcontractor.display_name)
        if not subcontractor:
            links = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "=", self.method_id.id)])
            now = fields.Datetime.now()
            if links and not any(link.machine_id._usable_until() > now for link in links):
                return self.env._("No machine that runs it is in use with a valid calibration.")
        return False

    def _blocked_reason(self, sample_type):
        """Why the way cannot be offered on the sample type now, or False when it can: it is unavailable, or its method
        states no sample to collect for the sample type, so the samples it needs could not be expected."""
        self.ensure_one()
        reason = self._unavailable_reason()
        if reason:
            return reason
        stated = (
            self.env[MODEL_SAMPLING_REQUIREMENT]
            .sudo()
            .search_count([("method_id", "=", self.method_id.id), ("sample_type_id", "=", sample_type.id)], limit=1)
        )
        if not stated:
            return self.env._(
                "%(method)s states no sampling requirement for %(sample_type)s.",
                method=self.method_id.display_name,
                sample_type=sample_type.display_name,
            )
        # Customers order accredited tests only; Sales and the laboratory see the accreditation on the line instead.
        if self.env.user.share and not self._accredited_on(sample_type):
            return self.env._("It cannot be ordered online; contact Sales.")
        return False

    def _accredited_on(self, sample_type):
        """Whether a customer may order the way on the sample type: an in-house way when a certificate of the laboratory
        covers it, a subcontracted one always, since its contract governs it."""
        self.ensure_one()
        return bool(self.subcontractor_id) or bool(self._applicability(sample_type).is_accredited)
