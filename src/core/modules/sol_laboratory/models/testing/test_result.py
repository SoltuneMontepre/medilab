from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_datetime, formatLang

from odoo.addons.sol_laboratory.constants.approvals import (
    APPROVAL_SYSTEM_CONTEXT,
    STATE_APPROVED,
    STATE_NONE,
    STATE_REJECTED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_REGULATION,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TYPE,
    MODEL_SIGNATURE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_RESULT_REJECTED
from odoo.addons.sol_laboratory.constants.results import (
    KIND_BELOW_LOQ,
    KIND_DESCRIPTIVE,
    KIND_MEASURED,
    KIND_NOT_DETECTED,
    NATURE_DESCRIPTIVE,
    RESULT_KINDS,
)
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_READER_GROUP
from odoo.addons.sol_laboratory.fields.nullable_float import NullableFloat
from odoo.addons.sol_laboratory.models.testing.machine_booking import ACTIVE_STATUSES
from odoo.addons.sol_laboratory.services.number_text import plain_digits

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultBase
else:
    TestResultBase = object

# The way of testing, sample type, unit and detection limits copied from the catalog, which a new version copies from
# the version it replaces.
SOURCE_FIELDS = ("parameter_method_id", "sample_type_id", "unit_id", "lod", "loq")
# The regulation and its limit copied for the requested comparison, which a new version copies from the version it
# replaces.
LIMIT_FIELDS = (
    "regulation_id",
    "comparison_requested",
    "limit_unit_id",
    "limit_min_set",
    "limit_min",
    "limit_max_set",
    "limit_max",
    "limit_decimals",
    "limit_text",
    "limit_clause",
)
# Fields only the system sets, so the approval chain, who entered the result and what was copied from the catalog
# cannot be bypassed.
SYSTEM_FIELDS = frozenset(
    {
        "is_reported",
        "entered_by_id",
        "entered_at",
        "status",
        "version",
        "replaces_id",
        "is_replaced",
        "check_warning",
        "booking_id",
        "machine_id",
        *SOURCE_FIELDS,
        *LIMIT_FIELDS,
    }
)
# The status of a sample test while its reported result is in each approval state.
TEST_STATUS_BY_STATE = {
    STATE_NONE: "testing",
    STATE_REQUESTED: "result_entered",
    STATE_APPROVED: "approved",
    STATE_REJECTED: "testing",
}
# The most decimals a result shows.
MOST_DECIMALS = 15
# What only a draft result changes: the measured value, its decimals, its kind, the description and when the measurement
# started.
DRAFT_MEASUREMENT_FIELDS = frozenset({"value", "value_decimals", "result_kind", "value_text", "started_at"})
# What the tester enters, and what was copied with it: edits stop once a signature stands.
CONTENT_FIELDS = frozenset(
    {
        *DRAFT_MEASUREMENT_FIELDS,
        "conclusion",
        *SOURCE_FIELDS,
        *LIMIT_FIELDS,
    }
)


# Kết Quả Thử Nghiệm
class TestResult(models.Model, TestResultBase):
    _name = MODEL_TEST_RESULT
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_APPROVAL_MIXIN]
    _description = "Test Result"
    _order = "sample_test_id, entered_at desc, version desc, id desc"
    # A result is signed, never archived or deleted.
    _permission_actions = ("read", "create", "edit", "sign")
    # The Medilab Mobile screen that opens it.
    _mobile_screen = "test_result"

    if not TYPE_CHECKING:
        # The sample test measured.
        sample_test_id = fields.Many2one(
            MODEL_SAMPLE_TEST, required=True, ondelete="restrict", index=True, readonly=True
        )
        # The sample measured, shown by its lab code.
        sample_id = fields.Many2one(related="sample_test_id.sample_id")
        # The parameter measured.
        parameter_id = fields.Many2one(related="sample_test_id.parameter_id")
        # The subcontractor that tested it; empty when the laboratory tested it in-house.
        subcontractor_id = fields.Many2one(related="sample_test_id.subcontractor_id")
        # The way of testing the result is measured by, copied from the sample test when the result is created.
        parameter_method_id = fields.Many2one(
            MODEL_PARAMETER_METHOD,
            string="Way of Testing",
            compute="_compute_source",
            store=True,
            ondelete="restrict",
            index="btree_not_null",
        )
        # The sample's type when the result is created, which the unit, detection limits and regulation limit are
        # copied for.
        sample_type_id = fields.Many2one(MODEL_SAMPLE_TYPE, compute="_compute_source", store=True, ondelete="restrict")
        # Limit of detection, copied from the way of testing on the sample type, in the unit; empty when it states none.
        lod = NullableFloat(string="LOD", compute="_compute_source", store=True, min_display_digits=1)
        # Limit of quantification, copied from the way of testing on the sample type, in the unit; empty when it states
        # none.
        loq = NullableFloat(string="LOQ", compute="_compute_source", store=True, min_display_digits=1)
        # The sample's regulation when the result is created; empty when none.
        regulation_id = fields.Many2one(MODEL_REGULATION, compute="_compute_limit", store=True, ondelete="restrict")
        # True when the regulation limits the parameter on some sample type, so the tester assesses the result against
        # it; a parameter the regulation never limits is outside the requested comparison.
        comparison_requested = fields.Boolean(compute="_compute_limit", store=True)
        # True for the result reported to the customer: the latest one entered for the sample test.
        is_reported = fields.Boolean(string="Reported Result", readonly=True, copy=False)
        # Number the tester read in the unit, stored exactly, also below the LOQ or LOD; empty until the tester enters it,
        # which is not zero, and for a descriptive result or a result reported below a limit without a reading.
        value = NullableFloat(min_display_digits=1)
        # Decimals the value shows at least, such as 3 for 0.010: copied from the way of testing, or the decimals the
        # number was typed with on Medilab Mobile, through the assistant or, when more, on the subcontractor portal.
        value_decimals = fields.Integer(
            string="Decimals", compute="_compute_value_decimals", store=True, readonly=False
        )
        # How the result is reported: a measured value, below the LOQ or not detected for a quantitative way, suggested
        # from the value and the copied LOD and LOQ and changeable by the tester; a description for a descriptive way;
        # empty until a result is entered.
        result_kind = fields.Selection(
            RESULT_KINDS, string="Result Kind", compute="_compute_result_kind", store=True, readonly=False, copy=True
        )
        # Whether the way of testing gives numbers or descriptions, which decides the kinds offered.
        result_nature = fields.Selection(related="parameter_method_id.result_nature")
        # The tester's description of a descriptive result, such as "Colourless", in each language.
        value_text = fields.Char(string="Description", translate=True)
        # The result as printed, written by the system from its kind: the value with its decimals, "< 3 mg/L" below the
        # LOQ, "ND (LOD = 1 mg/L)" or "ND" when not detected, or the description.
        value_display = fields.Char(string="Result", compute="_compute_value_display")
        # The unit of the value, copied from the way of testing on the sample type.
        unit_id = fields.Many2one(
            MODEL_MEASUREMENT_UNIT, string="Unit", compute="_compute_source", store=True, ondelete="restrict"
        )
        # The unit of the copied minimum and maximum.
        limit_unit_id = fields.Many2one(
            MODEL_MEASUREMENT_UNIT, string="Limit Unit", compute="_compute_limit", store=True, ondelete="restrict"
        )
        # True when the copied limit has a minimum, which may be 0.
        limit_min_set = fields.Boolean(compute="_compute_limit", store=True)
        # Lowest allowed value, copied from the sample's regulation for the sample's type when the result is created.
        limit_min = fields.Float(string="Minimum", compute="_compute_limit", store=True, min_display_digits=1)
        # True when the copied limit has a maximum, which may be 0.
        limit_max_set = fields.Boolean(compute="_compute_limit", store=True)
        # Highest allowed value, copied from the sample's regulation for the sample's type when the result is created.
        limit_max = fields.Float(string="Maximum", compute="_compute_limit", store=True, min_display_digits=1)
        # Decimals the copied minimum and maximum show on the report, such as 2 for 0.50.
        limit_decimals = fields.Integer(compute="_compute_limit", store=True)
        # The limit as text, copied from the sample's regulation, in each language.
        limit_text = fields.Char(string="Limit", compute="_compute_limit", store=True, translate=True)
        # Where the regulation sets the limit, such as Table 1, item 12, copied from the sample's regulation, in each
        # language.
        limit_clause = fields.Char(string="Clause", compute="_compute_limit", store=True, translate=True)
        # Title of the regulation, in the reader's language.
        regulation_name = fields.Char(related="regulation_id.name", string="Regulation Title")
        # The legal document that issues the regulation.
        regulation_document = fields.Char(related="regulation_id.issuing_document")
        # Address of the regulation's official text.
        regulation_url = fields.Char(related="regulation_id.official_url")
        # True when the comparison is requested but no limit was copied: the regulation sets none for the parameter on
        # the sample's exact type.
        limit_missing = fields.Boolean(compute="_compute_limit_missing")
        # The Odoo user who entered the result: a lab QA, or a subcontractor's person for an outsourced test.
        entered_by_id = fields.Many2one(
            "res.users",
            string="Entered By",
            required=True,
            readonly=True,
            ondelete="restrict",
            default=lambda self: self.env.user,
        )
        # When the result was entered, which is when the measurement counts as done.
        entered_at = fields.Datetime(string="Entered At", required=True, readonly=True, default=fields.Datetime.now)
        # The booking the measurement ran in; entering the result frees its machine. Empty for an outsourced test.
        booking_id = fields.Many2one(
            MODEL_MACHINE_BOOKING,
            string="Booking",
            compute="_compute_measurement",
            store=True,
            readonly=True,
            ondelete="restrict",
            index=True,
        )
        # The tester who runs the booking.
        booking_person_id = fields.Many2one(related="booking_id.person_id", string="Tester")
        # When the booking started.
        booking_starts_at = fields.Datetime(related="booking_id.starts_at", string="Start")
        # When the booking ended.
        booking_ends_at = fields.Datetime(related="booking_id.ends_at", string="End")
        # Where the booking is.
        booking_status = fields.Selection(related="booking_id.status", string="Booking Status")
        # The machine the measurement ran on, taken from the booking the form is saved with; empty when outsourced.
        machine_id = fields.Many2one(
            MODEL_MACHINE, compute="_compute_measurement", store=True, readonly=True, ondelete="restrict"
        )
        # When the measurement started, taken from the booking's start and correctable by the tester.
        started_at = fields.Datetime(string="Started At", compute="_compute_started_at", store=True, readonly=False)
        # The tester's assessment against the copied limit: pass, fail or insufficient basis; empty outside the requested
        # comparison.
        conclusion = fields.Selection([("pass", "Pass"), ("fail", "Fail"), ("insufficient", "Insufficient Basis")])
        # True when the current user may assess the result against the regulation: on a draft, or before signing a
        # result a subcontractor entered on the portal.
        can_assess_conclusion = fields.Boolean(compute="_compute_can_assess_conclusion")
        # Where the result is in its approval.
        status = fields.Selection(
            [
                (STATE_NONE, "Draft"),
                (STATE_REQUESTED, "Awaiting Approval"),
                (STATE_APPROVED, "Approved"),
                (STATE_REJECTED, "Rejected"),
            ],
            required=True,
            default=STATE_NONE,
            readonly=True,
            copy=False,
            index=True,
        )
        # Version of the result, 1 for the first and one higher for each version a change request creates.
        version = fields.Integer(required=True, default=1, readonly=True, copy=False)
        # The version this result replaces; empty for version 1.
        replaces_id = fields.Many2one(MODEL_TEST_RESULT, readonly=True, copy=False, ondelete="restrict")
        # True when a newer version replaces this result.
        is_replaced = fields.Boolean(string="Replaced", readonly=True, copy=False)
        # The signatures and rejections given on the result, withdrawn ones included.
        signature_ids = fields.Many2many(MODEL_SIGNATURE, compute="_compute_signature_ids", string="Signatures")
        # True when the result is rejected and the current user may enter the retest on its sample test.
        can_retest = fields.Boolean(compute="_compute_can_retest")
        # The open testing task of a rejected result's sample test, which its head may give to another tester.
        retest_task_id = fields.Many2one(MODEL_TASK, compute="_compute_can_retest")
        # The person the retest of a rejected result is assigned to.
        retest_assignee_id = fields.Many2one(MODEL_PERSON, compute="_compute_can_retest", string="Retest Assigned To")
        # The test request of the result's sample.
        request_id = fields.Many2one(related="sample_test_id.sample_id.request_id", string="Test Request")
        # The latest report of the request.
        report_id = fields.Many2one(
            MODEL_TEST_REPORT, compute="_compute_report_id", string="Test Report", groups=TEST_REPORT_READER_GROUP
        )

    _replaces_unique = models.Constraint("UNIQUE(replaces_id)", "A result is replaced by one newer version.")
    _one_reported = models.UniqueIndex(
        "(sample_test_id) WHERE is_reported AND NOT is_replaced", "A sample test has one reported result."
    )
    _decimals_range = models.Constraint(
        "CHECK(value_decimals BETWEEN 0 AND 15)", "A result shows between 0 and 15 decimals."
    )

    @api.depends("sample_test_id", "entered_at")
    @api.depends_context("tz", "lang")
    def _compute_display_name(self):
        for result in self:
            test = result.sudo().sample_test_id
            entered = format_datetime(self.env, result.entered_at)
            result.display_name = f"{test.sample_id.code} – {test.parameter_id.name} ({entered})"

    def _compute_signature_ids(self):
        signatures = self._approval_signatures()
        for result in self:
            result.signature_ids = signatures.get(result.id, self.env[MODEL_SIGNATURE])

    @api.depends_context("uid")
    @api.depends("status", "entered_by_id")
    def _compute_can_assess_conclusion(self):
        for result in self:
            result.can_assess_conclusion = result.status == STATE_NONE or (
                result.status == STATE_REQUESTED
                and bool(result.sudo().entered_by_id.share)
                and not result._approval_has_standing()
                and result.approval_can_sign
            )

    def _document_code(self):
        """A push and Medilab Mobile name a result by its sample's lab code."""
        return self.sample_id.code

    def _email_reference(self):
        """A notice names a result by its sample and parameter; the time it was entered stays on its own screen."""
        self.ensure_one()
        test = self.sudo().sample_test_id
        return f"{test.sample_id.code} – {test.parameter_id.name}"

    # The copy and the decimals are computed apart: the form sends the editable decimals, and Odoo then leaves
    # every field of the same compute method as it was given.
    @api.depends("sample_test_id")
    def _compute_source(self):
        # Only the sample test is a dependency, so later catalog edits leave the copy as it was.
        for result in self:
            if result.replaces_id:
                # A new version keeps what was copied with the version it replaces.
                result.update({name: result.replaces_id[name] for name in SOURCE_FIELDS})
                continue
            test = result.sample_test_id.sudo()
            sample_type = test.sample_id.sample_type_id
            way = test.parameter_method_id or (
                test.parameter_id._default_way(sample_type) if test.parameter_id else False
            )
            applicability = way._applicability(sample_type) if way else self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE]
            result.parameter_method_id = way
            result.sample_type_id = sample_type
            result.unit_id = applicability.unit_id
            result.lod = applicability.lod
            result.loq = applicability.loq

    @api.depends("sample_test_id")
    def _compute_value_decimals(self):
        for result in self:
            result.value_decimals = result._applicability().result_decimals

    @api.depends("sample_test_id")
    def _compute_limit(self):
        # Only the sample test is a dependency, so a later change to the regulation leaves the copy as it was.
        for result in self:
            if result.replaces_id:
                # A new version keeps the limit copied with the version it replaces.
                result.update({name: result.replaces_id[name] for name in LIMIT_FIELDS})
                continue
            regulation = result.sample_test_id.sudo().sample_id.regulation_id
            limit = result._regulation_limit()
            result.regulation_id = regulation
            result.comparison_requested = result.sample_test_id._comparison_requested()
            result.limit_unit_id = limit.unit_id
            result.limit_min_set = limit.min_set
            result.limit_min = limit.min_value
            result.limit_max_set = limit.max_set
            result.limit_max = limit.max_value
            result.limit_decimals = limit.decimals
            result.limit_text = limit.limit_text
            result.limit_clause = limit.clause

    @api.depends("comparison_requested", "limit_min_set", "limit_max_set", "limit_text")
    def _compute_limit_missing(self):
        for result in self:
            result.limit_missing = result.comparison_requested and not (
                result.limit_min_set or result.limit_max_set or result.limit_text
            )

    # The start has its own compute: the form sends the editable start, and Odoo then leaves every field of the same
    # compute method as it was given, which would lose the booking and machine.
    @api.depends("sample_test_id")
    def _compute_measurement(self):
        for result in self:
            if result.replaces_id:
                # A new version keeps the measurement of the version it replaces.
                result.booking_id = result.replaces_id.booking_id
                result.machine_id = result.replaces_id.machine_id
                continue
            test = result.sample_test_id.sudo()
            # A retest is measured in a new booking, so a booking an earlier result was measured in is not taken again.
            used = (test.result_ids - result).booking_id
            booking = (
                (test.booking_ids - used)
                .filtered(lambda other: other.status in (*ACTIVE_STATUSES, "done"))
                .sorted("starts_at")[-1:]
            )
            result.booking_id = booking
            result.machine_id = booking.machine_id

    @api.depends("booking_id")
    def _compute_started_at(self):
        for result in self:
            if result.replaces_id:
                result.started_at = result.replaces_id.started_at
                continue
            # Entering the result starts the measurement, so a booking whose slot has not begun yet started then.
            start = result.booking_id.starts_at
            result.started_at = min(start, result.entered_at) if start and result.entered_at else start

    # Only the value is a dependency, so a later change of the way's result type leaves the kind as it was.
    @api.depends("value")
    def _compute_result_kind(self):
        for result in self:
            if result.sudo().parameter_method_id.result_nature == NATURE_DESCRIPTIVE:
                result.result_kind = KIND_DESCRIPTIVE
            elif result.value is not False and result.value is not None:
                result.result_kind = result._suggested_kind()
            elif result.result_kind not in (KIND_BELOW_LOQ, KIND_NOT_DETECTED):
                # Default to measured so the dropdown never opens blank; validation still requires a number.
                result.result_kind = KIND_MEASURED

    @api.depends("result_kind", "value", "value_decimals", "value_text", "lod", "loq", "unit_id")
    @api.depends_context("lang")
    def _compute_value_display(self):
        for result in self:
            result.value_display = result._printed_text(self.env) or False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not self.env.su:
                for name in SYSTEM_FIELDS:
                    vals.pop(name, None)
            if vals.get("replaces_id"):
                # A new version is the system's copy of the result it replaces, not a measurement.
                continue
            test = self.env[MODEL_SAMPLE_TEST].browse(vals.get("sample_test_id"))
            refusal = test._result_refusal()
            if refusal:
                raise UserError(refusal)
            test = test.sudo()
            # A retest becomes the reported result; the earlier ones stay on record.
            vals["is_reported"] = True
            reported = test.result_ids.filtered("is_reported")
            reported.is_reported = False
            reported.flush_recordset(["is_reported"])
        results = super().create(vals_list)
        results._copy_limit_translations()
        entered = results.filtered(lambda result: not result.replaces_id)
        tests = entered.sample_test_id.sudo()
        tests._start()
        # Entering the result starts the measurement, which holds its machine until the result is sent; a proposed
        # booking is not needed.
        bookings = tests.booking_ids._open()
        bookings.filtered(lambda booking: booking.status == "scheduled")._set({"status": "in_progress"})
        proposed = bookings.filtered(lambda booking: booking.status == "proposed")
        proposed._set({"status": "cancelled"})
        if proposed:
            proposed._plan(proposed.department_id)
        return results

    def _release_machine(self):
        """End the measurements of the results' sample tests, which frees their machines for the plan."""
        bookings = self.sample_test_id.sudo().booking_ids.filtered(lambda booking: booking.status in ACTIVE_STATUSES)
        bookings._set({"status": "done"})
        if bookings:
            bookings._plan(bookings.department_id)

    @api.constrains("machine_id")
    def _check_machine(self):
        for result in self:
            if result.machine_id and result.subcontractor_id:
                raise ValidationError(self.env._("An outsourced result has no machine: %s", result.display_name))

    @api.constrains("value", "result_kind")
    def _check_not_negative(self):
        # A new version is the system's copy of a result already accepted, so it is not checked again.
        for result in self.filtered(lambda result: not result.replaces_id):
            if (
                result.result_kind == KIND_MEASURED
                and result.value < 0
                and not result.sudo().parameter_method_id.allows_negative
            ):
                raise ValidationError(
                    self.env._(
                        "%s cannot be negative; report a reading under the detection limit as not detected.",
                        result.display_name,
                    )
                )

    # Only a kind entered or suggested is checked, so a free text result from before kinds existed, kept as a
    # description on a quantitative way, stays as it was until its kind changes; a new version is checked once its kind
    # differs from the one it copied.
    @api.constrains("result_kind")
    def _check_result_kind(self):
        for result in self.filtered(
            lambda result: bool(result.result_kind) and result.result_kind != result.replaces_id.result_kind
        ):
            descriptive = result.sudo().parameter_method_id.result_nature == NATURE_DESCRIPTIVE
            if descriptive != (result.result_kind == KIND_DESCRIPTIVE):
                if descriptive:
                    raise ValidationError(
                        self.env._(
                            "%s takes a description: its way of testing gives descriptive results.", result.display_name
                        )
                    )
                raise ValidationError(
                    self.env._(
                        "%s is reported as a measured value, below the LOQ or not detected: its way of testing gives "
                        "quantitative results.",
                        result.display_name,
                    )
                )
            if result.result_kind == KIND_BELOW_LOQ and result.loq is False:
                raise ValidationError(
                    self.env._(
                        "%s cannot be reported below the LOQ: its way of testing states no LOQ on the sample's type.",
                        result.display_name,
                    )
                )

    @api.constrains("conclusion")
    def _check_conclusion(self):
        # Only a requested comparison is assessed, and a missing limit is never a basis for passing or failing.
        for result in self.filtered("conclusion"):
            if not result.comparison_requested:
                raise ValidationError(
                    self.env._(
                        "%s is outside the requested regulation comparison, so it takes no conclusion.",
                        result.display_name,
                    )
                )
            if result.limit_missing and result.conclusion != "insufficient":
                raise ValidationError(
                    self.env._(
                        "The regulation sets no limit for %s on the sample's type, so it can only be assessed as "
                        "insufficient basis.",
                        result.display_name,
                    )
                )

    def write(self, vals):
        moves = "sample_test_id" in vals and any(result.sample_test_id.id != vals["sample_test_id"] for result in self)
        if not self.env.su and (moves or SYSTEM_FIELDS & set(vals)):
            raise UserError(
                self.env._("The system sets the sample test, entry, status and copied catalog values of a result.")
            )
        if not self.env.su and not self.env.context.get(APPROVAL_SYSTEM_CONTEXT):
            unsigned = self.filtered(lambda result: result.status != STATE_NONE and not result._approval_has_standing())
            if DRAFT_MEASUREMENT_FIELDS & set(vals) and unsigned:
                raise UserError(self.env._("Only a draft result can change its measured value or start time."))
            if "conclusion" in vals and unsigned.filtered(lambda result: not result.can_assess_conclusion):
                raise UserError(
                    self.env._(
                        "Only a draft result, or a subcontractor's result waiting for your approval, can be assessed."
                    )
                )
        return super().write(vals)

    def _send_from_portal(self):
        """A result a subcontractor entered on the portal goes straight to the head of department for approval."""
        self.ensure_one()
        self._approval_start()
        self._approval_set_state(STATE_REQUESTED)

    def action_request_sign(self):
        self.ensure_one()
        self._check_signable()
        return super().action_request_sign()

    def action_sign(self):
        self.ensure_one()
        self._check_signable()
        sending = self.status == STATE_NONE
        signed = super().action_sign()
        if sending:
            # Sending the result ends its measurement, unless the tester marked it finished before.
            self._release_machine()
        return signed

    def _check_signable(self):
        """Refuse a result that cannot be sent or approved as it is, before a signing code is asked."""
        if self.status == STATE_NONE:
            test = self.sudo().sample_test_id
            if test.status != test._work_status():
                raise UserError(
                    self.env._("Only a result of a sample test in testing or outsourced is sent for approval.")
                )
            if not self.is_reported:
                raise UserError(self.env._("Only the reported result of a sample test is sent for approval."))
            if not self._is_entered():
                raise UserError(self._entry_missing_message())
            if self.comparison_requested and not self.conclusion:
                raise UserError(
                    self.env._(
                        "Assess the result against the regulation as pass, fail or insufficient basis before sending it."
                    )
                )
        elif self.status == STATE_REQUESTED and self.comparison_requested and not self.conclusion:
            raise UserError(
                self.env._(
                    "Assess the result against the regulation as pass, fail or insufficient basis before approving it."
                )
            )

    @api.depends_context("uid")
    @api.depends("status", "sample_test_id.can_enter_result")
    def _compute_can_retest(self):
        for result in self:
            rejected = result.status == STATE_REJECTED
            result.can_retest = rejected and result.sample_test_id.can_enter_result
            task = rejected and result.sample_test_id.sudo()._testing_task()
            result.retest_task_id = task and task.can_edit and task
            result.retest_assignee_id = task.assignee_id if task else False

    @api.depends("request_id.report_ids")
    def _compute_report_id(self):
        for result in self:
            result.report_id = result.request_id.report_ids.sorted("id", reverse=True)[:1]

    def _open_form(self, record):
        """The form of the record."""
        return {
            "type": "ir.actions.act_window",
            "res_model": record._name,
            "res_id": record.id,
            "views": [(False, "form")],
        }

    def action_open_request(self):
        """The test request of the result."""
        self.ensure_one()
        return self._open_form(self.request_id)

    def action_open_report(self):
        """The latest report of the result's request."""
        self.ensure_one()
        return self._open_form(self.report_id)

    def action_retest(self):
        """The tester enters the retest of a rejected result as a new result of its sample test."""
        self.ensure_one()
        return self.sample_test_id.action_enter_result()

    def action_reassign_retest(self):
        """The head gives the retest of a rejected result to another tester of the department."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_task_reassign")
        action["context"] = {"active_model": MODEL_TASK, "active_ids": self.retest_task_id.ids}
        return action

    def action_withdraw(self):
        """A sent result taken back by its tester gives them their testing task again."""
        withdrawn = super().action_withdraw()
        if self.status == STATE_NONE and self.sudo().entered_by_id.share and not self.replaces_id:
            self._approval_start()
            self.sudo()._approval_set_state(STATE_REQUESTED)
            return withdrawn
        if self.status == STATE_NONE and self.is_reported:
            self.sudo().sample_test_id._reopen_testing_task()
        return withdrawn

    def _regulation_limit(self):
        # Only the limit for the sample's exact type applies; a broader type's limit is never used.
        self.ensure_one()
        return self.sample_test_id.sudo().sample_id.regulation_id.limit_ids.filtered(
            lambda limit: (
                limit.parameter_id == self.sample_test_id.parameter_id and limit.sample_type_id == self.sample_type_id
            )
        )

    def _limit_range(self, env):
        """The copied minimum and maximum in the language of env, such as "≤ 0.010", with their decimals, or else the
        decimals they have; empty when neither is set."""
        self.ensure_one()
        low = self.limit_min_set and formatLang(
            env, self.limit_min, digits=self.limit_decimals or plain_digits(self.limit_min)
        )
        high = self.limit_max_set and formatLang(
            env, self.limit_max, digits=self.limit_decimals or plain_digits(self.limit_max)
        )
        if low and high:
            return f"{low} – {high}"
        if high:
            return f"≤ {high}"
        return f"≥ {low}" if low else ""

    def _applicability(self):
        # The decimals of the way of testing on the sample type; empty when it does not apply to it.
        self.ensure_one()
        if not self.parameter_method_id:
            return self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE]
        return self.parameter_method_id.sudo()._applicability(self.sample_type_id)

    def _suggested_kind(self):
        """The kind the value suggests: not detected below the copied LOD, below the LOQ below the copied LOQ, and a
        measured value otherwise; without an LOD only below the LOQ is suggested."""
        self.ensure_one()
        if self.lod is not False and self.value < self.lod:
            return KIND_NOT_DETECTED
        if self.loq is not False and self.value < self.loq:
            return KIND_BELOW_LOQ
        return KIND_MEASURED

    def _below_threshold(self):
        """True when the value is below the copied LOD or LOQ, whatever kind the tester chose."""
        self.ensure_one()
        if self.value is False or self.value is None:
            return False
        return any(threshold is not False and self.value < threshold for threshold in (self.lod, self.loq))

    def _is_measured(self):
        """True for a measured number, which is compared with the regulation limit and the past results."""
        self.ensure_one()
        return self.result_kind == KIND_MEASURED and self.value is not False and self.value is not None

    def _is_entered(self):
        """True when the result says something to send: a measured value, below the LOQ, not detected, or a
        description."""
        self.ensure_one()
        if self.result_kind == KIND_DESCRIPTIVE:
            return bool((self.value_text or "").strip())
        return self.result_kind in (KIND_BELOW_LOQ, KIND_NOT_DETECTED) or self._is_measured()

    def _entry_missing_message(self):
        if self.result_nature == NATURE_DESCRIPTIVE or self.result_kind == KIND_DESCRIPTIVE:
            return self.env._("Describe the result.")
        return self.env._("Enter the measured value, or report the result below the LOQ or not detected.")

    def _shows_unit(self):
        """True when the result prints its unit apart: a measured value; the other kinds print it in their text."""
        self.ensure_one()
        return self.result_kind not in (KIND_BELOW_LOQ, KIND_NOT_DETECTED, KIND_DESCRIPTIVE)

    def _printed_text(self, env):
        """The result as the report prints it in the language of env, written from its kind: the value with its
        decimals, "< 3 mg/L" below the LOQ, "ND (LOD = 1 mg/L)" not detected, or "ND" without an LOD, or the
        description; empty before anything is entered."""
        self.ensure_one()
        if self.result_kind == KIND_DESCRIPTIVE:
            return self.with_env(env).value_text or ""
        if self.result_kind == KIND_BELOW_LOQ:
            return f"< {self._threshold_text(env, self.loq)}"
        if self.result_kind == KIND_NOT_DETECTED:
            if self.lod is False:
                return env._("ND")
            return env._("ND (LOD = %s)", self._threshold_text(env, self.lod))
        if self.value is False or self.value is None:
            return ""
        return formatLang(env, self.value, digits=self._shown_decimals(), rounding_method="HALF-UP")

    def _shown_decimals(self):
        """The decimals the value shows: those of the result, or more when the value was typed with more, so a typed
        digit is never rounded away."""
        self.ensure_one()
        return min(MOST_DECIMALS, max(self.value_decimals, plain_digits(self.value)))

    def _threshold_text(self, env, threshold):
        """The copied LOD or LOQ with the decimals it is stated with and the unit, in the language of env."""
        if threshold is False:
            return ""
        shown = formatLang(env, threshold, digits=plain_digits(threshold), rounding_method="HALF-UP")
        unit = self.unit_id.with_env(env).sudo().name
        return f"{shown} {unit}" if unit else shown

    def _copy_limit_translations(self):
        # The computed copy holds one language; the report needs the limit text and clause in each.
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        for result in self.sudo():
            source = result.replaces_id or result._regulation_limit()
            if source.limit_text:
                result.update_field_translations(
                    "limit_text", {lang: source.with_context(lang=lang).limit_text for lang in langs}
                )
            clause = "limit_clause" if result.replaces_id else "clause"
            if source[clause]:
                result.update_field_translations(
                    "limit_clause", {lang: source.with_context(lang=lang)[clause] for lang in langs}
                )

    def _approval_check_actor(self, rejecting=False):
        level = super()._approval_check_actor(rejecting)
        if (
            not rejecting
            and self.entered_by_id == self.env.user
            and level not in self._approval_sending_level() | self._approval_final_level()
        ):
            raise UserError(self.env._("You entered this result, so another person must sign this level."))
        return level

    def _approval_signs_again(self, level):
        # The head of department who entered and sent a result also approves it at the last level.
        return self.entered_by_id == self.env.user and level == self._approval_final_level()

    def _approval_sending_level(self):
        """The first level of a result signed at more than one level: signing it sends the result, any other approves
        it."""
        levels = self._approval_levels()
        return levels[:1] if len(levels) > 1 else levels.browse()

    def _approval_next_level(self, rows):
        level = super()._approval_next_level(rows)
        if self.status != STATE_NONE and level == self._approval_sending_level():
            return (self._approval_levels() - level).filtered(lambda other: other not in rows.level_id)[:1]
        return level

    def _approval_final_level(self):
        """The last level of the result, the head of department's: its signer may approve a result they entered."""
        return self._approval_levels()[-1:]

    def _approval_department(self):
        # The department that sent the test to its subcontractor; else the department the test belongs to, also once its
        # testing task is done, for the change requests on it, and before it has one, such as a test the Lab Head
        # outsourced before a department received its sample.
        test = self.sample_test_id
        if test.subcontractor_id and test.outsourced_by_department_id:
            return test.outsourced_by_department_id
        return test._testing_department()

    def _approval_department_matches(self, department, person):
        # A result whose test belongs to no department, such as one the customer accepted on a subcontracted way that no
        # in-house way of the sample's type backs, is approved by the Lab Head, who belongs to every department.
        if not department:
            return bool(person) and self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        return super()._approval_department_matches(department, person)

    def _approval_content_fields(self):
        return CONTENT_FIELDS

    def _approval_process_completed(self):
        # The head's approval or rejection is final: a rejected result stays on record and a retest adds a new one.
        # Only the lab head's rejection of the report withdraws the approval of an approved result.
        return self.status in (STATE_APPROVED, STATE_REJECTED)

    def _change_request_open(self):
        # A rejected result is corrected by a retest, but a rejected correction may belong to a reported sample, which
        # takes no retest, so it is corrected again by a change request.
        return not self.is_replaced and (
            self.status == STATE_APPROVED or (self.status == STATE_REJECTED and bool(self.replaces_id))
        )

    def _new_version(self, change_request):
        """Replace the result by its next version, unsigned and reported in its place; its test goes back to testing in
        the queue of the department that tested it, with the change to make, and its request's unissued report stops
        waiting for signature until the new version is approved."""
        self.ensure_one()
        result = self.sudo()
        result.is_replaced = True
        result.flush_recordset(["is_replaced"])
        version = result.copy(
            {
                "is_reported": result.is_reported,
                "version": result.version + 1,
                "replaces_id": result.id,
            }
        )
        test = version.sample_test_id
        self.env[MODEL_TEST_REPORT]._stop_signing(
            test.sample_id.request_id, self.env._("A reported result is corrected.")
        )
        test._progress(test._work_status())
        task = test._open_testing_task(test._testing_department(), change_request.requested_change)
        corrector = change_request.sudo().corrector_id
        if corrector and corrector.department_id == task.department_id:
            task.write(
                {
                    "assignee_id": corrector.id,
                    "assigned_by_id": change_request.sudo().requested_by_id.id,
                    "status": "assigned",
                }
            )
        return version

    def _default_corrector(self):
        """The tester who held the last testing task of the result's test, while they may still correct it; nobody
        otherwise, so the correction waits in the department's queue."""
        self.ensure_one()
        holder = self.sudo().sample_test_id._latest_testing_task().assignee_id
        return holder if holder in self._correctors() else holder.browse()

    def _follow_corrector(self, person):
        """A corrected version not sent yet is entered by the person who corrects it, so they book its machine, are told
        of its rejection and are kept from approving what they entered."""
        user = person.sudo().user_id
        drafts = self.sudo().filtered(lambda result: bool(result.replaces_id) and result.status == STATE_NONE)
        if user and drafts:
            drafts.entered_by_id = user

    def _correctors(self):
        """The people who may correct the result: those of the department testing it who are authorized to test its
        parameter."""
        self.ensure_one()
        test = self.sudo().sample_test_id
        department = test._testing_department()
        if not department:
            return self.env[MODEL_PERSON].sudo()
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION]
        people = self.env[MODEL_PERSON].sudo().search([("department_id", "=", department.id)])
        return people.filtered(lambda person: authorizations._authorized(person, test.parameter_id))

    def _checked_corrector(self, corrector):
        """The person a correction of the result is assigned to: the one chosen, who belongs to the department testing
        it, or the default corrector when none is chosen."""
        self.ensure_one()
        if not corrector:
            return self._default_corrector()
        department = self.sudo().sample_test_id._testing_department()
        if corrector.sudo().department_id != department:
            raise UserError(
                self.env._(
                    "%(person)s is not in %(department)s, which corrects the result.",
                    person=corrector.sudo().name,
                    department=department.name,
                )
            )
        self.env[MODEL_PARAMETER_AUTHORIZATION]._check_authorized(corrector, self.sudo().sample_test_id.parameter_id)
        return corrector

    def _approval_set_state(self, state):
        self.status = state
        if self.is_reported:
            status = TEST_STATUS_BY_STATE[state]
            test = self.sample_test_id
            test._progress(test._work_status() if status == "testing" else status)
            if state == STATE_APPROVED:
                self.env[MODEL_TEST_REPORT]._follow_corrections(test.sample_id.request_id)
            if state == STATE_REJECTED and not self.replaces_id:
                # The rejected result stays on record, and a new testing task with the reason goes back to the tester
                # who held the last one, or waits in the queue of the department that tested it when nobody did or that
                # tester may no longer take it, unless one is still open. A rejected correction is redone by a change
                # request.
                task = test._latest_testing_task()
                if task.status == "done":
                    retest = test._open_testing_task(task.department_id, self._approval_rejection_reason())
                    tester = task.assignee_id
                    if (
                        tester
                        and retest
                        and retest._claimable_by(tester)
                        and self.env[MODEL_PARAMETER_AUTHORIZATION]._authorized(tester, test.parameter_id)
                    ):
                        retest.write({"assignee_id": tester.id, "status": "assigned"})
                    # The retest is measured in a new booking, which the department's plan proposes to the head.
                    self.env[MODEL_MACHINE_BOOKING]._plan(task.department_id)

    def _send_back(self, reason):
        """The lab head sends approved results back to their head of department's approval: only their approvals are
        withdrawn, so the signature that sent each result stands, and the head is told the reason."""
        for result in self.sudo():
            sending = result._approval_sending_level()
            approvals = result._approval_open_rows().filtered(lambda row: row.level_id not in sending)
            approvals._record_withdrawal()
            for approval in approvals:
                result._audit("withdraw", approval.level_name)
            result._approval_set_state(STATE_REQUESTED)
            result._notify_sent_back(approvals, reason)

    def _approval_notify_rejected(self, reason):
        self.ensure_one()
        # A rejection is final, so the result is rejected at most once.
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TEST_RESULT_REJECTED,
            self,
            f"test_result:{self.id}:rejected",
            *self._notice_texts("rejected", reason),
            partners=self.entered_by_id.partner_id,
        )
