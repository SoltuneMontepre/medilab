from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command, Domain
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.catalog import ACCEPTED, REGULATIONS_ACCEPTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_CODE_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_EXPECTED_SAMPLING,
    MODEL_HANDOVER_RECORD,
    MODEL_IR_ATTACHMENT,
    MODEL_LOCATION,
    MODEL_LOCK_MIXIN,
    MODEL_PACKAGING_TYPE,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_REGULATION,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_PORTION,
    MODEL_SAMPLE_RECEIVE_MORE,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TYPE,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_SAMPLE_INSUFFICIENT
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REQUEST_READER_GROUP
from odoo.addons.sol_laboratory.fields.written_text import WrittenChar
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleBase
else:
    SampleBase = object

CANCELLABLE_STATUSES = ("expected", "collecting", "received", "in_department", "on_hold", "testing")
FINISHED_STATUSES = ("rejected", "reported", "retained", "disposed", "returned", "cancelled")
RECEIPT_STATUS = {"good": "received", "unusable": "rejected", "insufficient": "on_hold"}
CONDITIONS = [("good", "Good"), ("unusable", "Unusable"), ("insufficient", "Insufficient")]
PHYSICAL_STATES = [("solid", "Solid"), ("liquid", "Liquid"), ("gas", "Gas"), ("semi_solid", "Semi-solid")]
HELD_INTAKE_FIELDS = frozenset({"received_count", "packaging_type_id", "storage_location"})
EXPECTED_INTAKE_FIELDS = HELD_INTAKE_FIELDS | {
    "physical_state",
    "condition",
    "condition_note",
    "sampling_location_id",
    "sample_form",
    "container_type",
}
INTAKE_FIELDS = {"expected": EXPECTED_INTAKE_FIELDS, "on_hold": HELD_INTAKE_FIELDS}
# Statuses of a sample being collected or received, when staff who may not edit it still attach its photos.
COLLECTION_PHOTO_STATUSES = ("expected", "collecting", "on_hold", "received")


def _intake_readonly(node):
    """The readonly expression of a form field for a user who may only record the intake of a sample."""
    field = node.get("name")
    if field in HELD_INTAKE_FIELDS:
        readonly = "status not in ('expected', 'on_hold')"
    elif field in EXPECTED_INTAKE_FIELDS:
        readonly = "status != 'expected'"
    else:
        return "1"
    return f"({node.get('readonly')}) or ({readonly})" if node.get("readonly") else readonly


def _record_id(value):
    """The id of a record, or the id given as it is."""
    return value.id if isinstance(value, models.BaseModel) else value


def _progress(statuses, sent, done):
    """The status of a sample or request whose parts have the statuses, given the part status that waits for approval
    and the one that is approved; None leaves it as it is."""
    if statuses and all(status == done for status in statuses):
        return "completed"
    if statuses and all(status in (sent, done) for status in statuses):
        return "awaiting_approval"
    if any(status in ("testing", "outsourced", sent, done) for status in statuses):
        return "testing"
    return None


# The sample fields the customer agreed on the order, which stay as they are once the request comes from it.
AGREED_SAMPLE_FIELDS = frozenset({"request_id", "customer_sample_name", "sample_type_id", "regulation_id", "test_ids"})


# Mẫu
class Sample(models.Model, SampleBase):
    _name = MODEL_SAMPLE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_CODE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Sample"
    _order = "id desc"
    _rec_name = "code"
    # A sample is cancelled, never archived or deleted.
    _permission_actions = ("read", "create", "edit")
    # The Medilab Mobile screen that opens it.
    _mobile_screen = "sample"
    _audit_children = ("test_ids", "handover_ids", "expected_sampling_ids", "return_ids", "portion_ids")

    if not TYPE_CHECKING:
        # Unique laboratory code (mã PTN) from a sequence, such as PTN.26.11.0001; the only name testers see.
        code = fields.Char(string="Lab Code", required=True, copy=False, readonly=True)
        # The test request the sample belongs to.
        request_id = fields.Many2one(
            MODEL_TEST_REQUEST, string="Test Request", required=True, ondelete="cascade", index=True
        )
        # Name the customer gives the sample, such as "Lavie bottled water 1 L", or its sample type's name in each
        # language when the customer gave none; hidden from testers.
        customer_sample_name = WrittenChar(
            string="Customer's Sample Name",
            required=True,
            translate=True,
            index="trigram",
            groups=TEST_REQUEST_READER_GROUP,
        )
        # The sample type (nền mẫu), such as bottled drinking water.
        sample_type_id = fields.Many2one(MODEL_SAMPLE_TYPE, required=True, ondelete="restrict", index=True)
        # Whether the sample is solid, liquid, gas or semi-solid; an expected sample from an order gets it at receipt.
        physical_state = fields.Selection(PHYSICAL_STATES)
        # Form the sample comes in, such as "whole bottle".
        sample_form = fields.Char(string="Form")
        # Container the sample comes in, such as "1 L bottle".
        container_type = fields.Char(string="Container")
        # The regulation the sample's results are compared with; empty when none.
        regulation_id = fields.Many2one(MODEL_REGULATION, ondelete="restrict", index="btree_not_null")
        # True when the sample's request comes from an order, so its type, regulation and tests stay as agreed.
        agreed_on_order = fields.Boolean(related="request_id.from_order")
        # True while the test request has no agreed details to preserve.
        request_in_draft = fields.Boolean(compute="_compute_request_in_draft")
        # Why the sample keeps a regulation that is no longer in force; empty while it is.
        regulation_notice = fields.Char(compute="_compute_regulation_notice")
        # Free notes about the sample.
        note = fields.Text()
        # Where the sample is in its lifecycle.
        status = fields.Selection(
            [
                ("expected", "Expected"),
                ("collecting", "Collecting"),
                ("received", "Received at Laboratory"),
                ("in_department", "In Department"),
                ("testing", "Testing"),
                ("awaiting_approval", "Awaiting Approval"),
                ("completed", "Completed"),
                ("reported", "Reported"),
                ("on_hold", "On Hold"),
                ("rejected", "Rejected"),
                ("retained", "Retained"),
                ("disposed", "Disposed"),
                ("returned", "Returned"),
                ("cancelled", "Cancelled"),
            ],
            required=True,
            default="expected",
            readonly=True,
            copy=False,
            index=True,
        )
        # When sample delivery staff first printed the sample's label, which handing it over to a department needs.
        label_printed_at = fields.Datetime(string="Label Printed At", readonly=True, copy=False)
        # True once the sample is received and signed for by the customer, so its label may be printed.
        label_ready = fields.Boolean(compute="_compute_label_ready")
        # When the laboratory received the sample in good condition; empty for an unusable or insufficient arrival.
        received_at = fields.Datetime(readonly=True, copy=False)
        # Person who received the sample in good condition.
        received_by_id = fields.Many2one(
            MODEL_PERSON, string="Received By", readonly=True, copy=False, ondelete="restrict"
        )
        # Physical samples that arrived.
        received_count = fields.Integer(string="Received Samples")
        # What the physical samples arrived in, such as a bottle.
        packaging_type_id = fields.Many2one(
            MODEL_PACKAGING_TYPE, string="Packaging", ondelete="restrict", index="btree_not_null"
        )
        # Condition staff decide on arrival, before any receipt: good, unusable or insufficient.
        condition = fields.Selection(CONDITIONS)
        # What was wrong with the sample on arrival.
        condition_note = fields.Text(string="Condition Note")
        # Where the sample is stored, such as "Fridge 2, shelf B".
        storage_location = fields.Char(string="Storage Location")
        # The location the sample was taken from, such as a sampling point.
        sampling_location_id = fields.Many2one(
            MODEL_LOCATION, string="Sampling Location", ondelete="restrict", index="btree_not_null"
        )
        # When the head of department last asked for the sample to be collected again.
        recollection_requested_at = fields.Datetime(readonly=True, copy=False)
        # Head of department who asked for the sample to be collected again.
        recollection_requested_by_id = fields.Many2one(
            MODEL_PERSON,
            string="Recollection Requested By",
            readonly=True,
            copy=False,
            ondelete="restrict",
        )
        # True when the current user may ask for the sample again: they head a department that tests it, and it is
        # insufficient on arrival or its subcontract delivery failed.
        can_collect_again = fields.Boolean(compute="_compute_can_collect_again")
        # Last day the sample is kept: the report date plus the sample type's retention days.
        retained_until = fields.Date(readonly=True, copy=False)
        # When the sample was disposed of.
        disposed_at = fields.Datetime(readonly=True, copy=False)
        # Person who disposed of the sample.
        disposed_by_id = fields.Many2one(
            MODEL_PERSON, string="Disposed By", readonly=True, copy=False, ondelete="restrict"
        )
        # How the sample was disposed of.
        disposal_note = fields.Text(string="Disposal Method")
        # Parameters tested on the sample.
        test_ids = fields.One2many(MODEL_SAMPLE_TEST, "sample_id", string="Tests")
        # Handovers of the sample to the departments that test it.
        handover_ids = fields.One2many(MODEL_SAMPLE_HANDOVER, "sample_id", string="Handovers")
        # True while a department that tests the sample has no handover of it yet.
        awaiting_handover = fields.Boolean(compute="_compute_handover_progress")
        # Notice naming the departments that have not recorded receipt of the handover.
        handover_notice = fields.Char(compute="_compute_handover_progress")
        # The departments that test the sample, each of which it is handed over to.
        test_department_ids = fields.Many2many(
            MODEL_DEPARTMENT, string="Testing Departments", compute="_compute_test_department_ids", compute_sudo=True
        )
        # Why staff may not record the sample's arrival yet, such as its request being a draft; empty once they may.
        receipt_notice = fields.Char(compute="_compute_receipt_notice", compute_sudo=True)
        # Containers, preservation and amounts expected for the sample, kept from the accepted quotation.
        expected_sampling_ids = fields.One2many(MODEL_EXPECTED_SAMPLING, "sample_id", string="Expected Sampling")
        # Number of physical samples expected: one for each sampling group.
        expected_sample_count = fields.Integer(string="Expected Samples", compute="_compute_expected_sample_count")
        # Photos of the sample taken when it was collected or received; hidden from testers.
        photo_ids = fields.Many2many(
            "ir.attachment",
            "medilab_sample_photo_rel",
            "sample_id",
            "attachment_id",
            string="Photos",
            groups=TEST_REQUEST_READER_GROUP,
        )

    _code_unique = models.Constraint("UNIQUE(code)", "The lab code of a sample must be unique.")

    @api.depends("request_id.status")
    def _compute_request_in_draft(self):
        for sample in self:
            request = sample.request_id.sudo()
            sample.request_in_draft = not request or request.status == "draft"

    @api.depends("regulation_id.valid_until")
    def _compute_regulation_notice(self):
        for sample in self:
            sample.regulation_notice = sample.regulation_id._expiry_notice() if sample.regulation_id else False

    @api.depends("test_ids.accepted_method_id", "test_ids.parameter_id", "sample_type_id")
    def _compute_test_department_ids(self):
        for sample in self:
            sample.test_department_ids = sample._test_departments()

    @api.depends("expected_sampling_ids.group_number")
    def _compute_expected_sample_count(self):
        for sample in self:
            sample.expected_sample_count = sample.expected_sampling_ids._expected_count()

    @api.depends("status", "recollection_requested_at", "test_ids.status", "test_ids.dispatch_ids.status")
    @api.depends_context("uid")
    def _compute_can_collect_again(self):
        for sample in self:
            sample.can_collect_again = (
                sample._collectable_again() and sample._heads_testing_department() and sample._has_permission("edit")
            )

    @api.depends("request_id.status")
    def _compute_receipt_notice(self):
        for sample in self:
            sample.receipt_notice = sample._receipt_refusal()

    def _receipt_refusal(self):
        """Why the sample's request does not let staff record its arrival yet; False once it does."""
        self.ensure_one()
        request = self.sudo().request_id
        if request.status == "draft":
            return self.env._("The samples of test request %s are received once it is confirmed.", request.code)
        return False

    def _check_receipt_allowed(self):
        for sample in self:
            refusal = sample._receipt_refusal()
            if refusal:
                raise UserError(refusal)

    @api.model_create_multi
    def create(self, vals_list):
        samples = super().create(vals_list)
        if self.env.context.get(REGULATIONS_ACCEPTED) is not ACCEPTED:
            samples.filtered("regulation_id")._check_regulation()
        if any("photo_ids" in vals for vals in vals_list):
            samples._link_photos()
        return samples

    def write(self, vals):
        if vals and self and self._writable_without_edit(vals):
            return self._write_as_intake(vals)
        if vals.get("status") and vals["status"] != "disposed" and any(sample.status == "disposed" for sample in self):
            raise UserError(
                self.env._(
                    "A disposed sample cannot be changed back: %s",
                    format_list(self.env, self.filtered(lambda sample: sample.status == "disposed").mapped("code")),
                )
            )
        agreed = AGREED_SAMPLE_FIELDS & set(vals)
        if agreed and not self.env.su and any(sample.request_id.from_order for sample in self.sudo()):
            raise UserError(
                self.env._(
                    "The customer agreed this sample's type, regulation and tests on the order; change them with a "
                    "revised quotation."
                )
            )
        if vals.get("status") and vals["status"] != "returned" and any(sample.status == "returned" for sample in self):
            raise UserError(
                self.env._(
                    "A returned sample cannot be changed back: %s",
                    format_list(self.env, self.filtered(lambda sample: sample.status == "returned").mapped("code")),
                )
            )
        result = super().write(vals)
        if {"regulation_id", "sample_type_id"} & set(vals):
            self.filtered("regulation_id")._check_regulation()
        if "photo_ids" in vals:
            self._link_photos()
        if "sample_type_id" in vals:
            self.test_ids._refresh_accreditation()
        return result

    @api.model
    def _has_intake_only_access(self):
        handovers = self.env[MODEL_SAMPLE_HANDOVER]
        return not self._has_permission("edit") and "all" in handovers._user_scopes("create")

    def _writable_without_edit(self, vals):
        """Whether a user who may not edit the samples may still write the values: the intake of an arriving sample,
        and the photos they uploaded to a sample being collected or received."""
        if self._has_permission("edit"):
            return False
        intake = self._has_intake_only_access()
        for sample in self:
            allowed = INTAKE_FIELDS.get(sample.status or "", frozenset()) if intake else frozenset()
            if sample._can_attach_collection_photo():
                allowed |= {"photo_ids"}
            if not vals.keys() <= allowed:
                return False
        return "photo_ids" not in vals or self._links_own_photos(vals["photo_ids"])

    def _links_own_photos(self, commands):
        """Whether the commands only link photos the user uploaded to this sample."""
        if len(self) != 1 or any(command[0] != Command.LINK for command in commands):
            return False
        ids = {command[1] for command in commands}
        photos = self.env[MODEL_IR_ATTACHMENT].sudo().browse(ids).exists()
        own = (self._name, self.id, False, self.env.uid)
        return len(photos) == len(ids) and all(
            (photo.res_model, photo.res_id, photo.res_field, photo.create_uid.id) == own for photo in photos
        )

    @api.model
    def get_view(self, view_id=None, view_type="form", **options):
        view = super().get_view(view_id, view_type, **options)
        if view_type == "form" and self._has_intake_only_access():
            arch = etree.fromstring(view["arch"])
            arch.set("edit", "True")
            photos = self._attaches_collection_photos()
            for node in arch.iter("field"):
                if node.get("name") == "photo_ids" and photos:
                    # Photos are added, never removed, while the sample is collected or received.
                    node.set("readonly", f"status not in {COLLECTION_PHOTO_STATUSES}")
                    node.set("class", "o_sample_photos_add_only")
                elif next(node.iterancestors("field"), None) is None:
                    node.set("readonly", _intake_readonly(node))
            view["arch"] = etree.tostring(arch, encoding="unicode")
        return view

    def lock_take(self):
        if (self._has_intake_only_access() and self.status in INTAKE_FIELDS) or self._can_attach_collection_photo():
            self.check_access("read")
            return super(Sample, self.sudo()).lock_take()
        return super().lock_take()

    def _write_receipt(self, vals):
        if not self._has_intake_only_access():
            return self.write(vals)
        return self._write_as_intake(vals)

    def _write_as_intake(self, vals):
        self.check_access("read")
        locks = self._check_lock()
        result = self.sudo().write(vals)
        locks._own_edits()._release("saved")
        return result

    def _check_regulation(self):
        # A regulation chosen for a sample, or a sample type chosen for a sample with one, is a new selection.
        for sample in self:
            sample.regulation_id._check_selectable(sample.sample_type_id)

    def _cancel(self):
        cancelled = self.filtered(lambda sample: sample.status in CANCELLABLE_STATUSES)
        cancelled.status = "cancelled"
        self.test_ids._cancel()
        # A held sample is no longer collected again.
        cancelled._open_collection_tasks().write({"status": "cancelled"})

    def _open_collection_tasks(self):
        tasks = self.env[MODEL_TASK].sudo()
        return tasks.search(
            Domain("type_id.code", "=", SAMPLE_COLLECTION_CODE)
            & Domain("document_model", "=", MODEL_SAMPLE)
            & Domain("document_id", "in", self.ids)
            & tasks._in_use_domain()
        )

    def _follow_tests(self):
        """Move the samples, then their test requests, along with their tests. Cancelled tests and samples, and
        rejected samples, do not count."""
        # A completed sample goes back to testing when the lab head sends one of its results back.
        for sample in self.filtered(
            lambda sample: sample.status in ("received", "in_department", "testing", "awaiting_approval", "completed")
        ):
            tests = sample.test_ids.filtered(lambda test: test.status != "cancelled")
            if sample.test_ids and not tests:
                sample.status = "cancelled"
                continue
            status = _progress(tests.mapped("status"), "result_entered", "approved")
            if status and status != sample.status:
                sample.status = status
        for request in self.request_id:
            samples = request.sample_ids.filtered(lambda sample: sample.status not in ("cancelled", "rejected"))
            status = _progress(samples.mapped("status"), "awaiting_approval", "completed")
            if status in request._next_statuses():
                request._set_status(status)

    def _in_use_domain(self):
        return Domain("status", "not in", FINISHED_STATUSES)

    @api.depends("received_at", "handover_line_ids.record_id.status")
    def _compute_label_ready(self):
        signed = (
            self.sudo()
            .handover_line_ids.filtered(
                lambda line: (
                    line.record_id.status == "signed" and line.record_id.request_id == line.sample_id.request_id
                )
            )
            .sample_id
        )
        for sample in self:
            sample.label_ready = bool(sample.received_at) and sample in signed

    def _samples_for_labels(self, *, allow_partial=False):
        """Only received samples the customer acknowledged on a signed record of their request may be labelled."""
        self.check_access("read")
        # Read signature status even for staff who may print labels but cannot open the customer's signed record.
        signed_lines = self.sudo().handover_line_ids.filtered(
            lambda line: line.record_id.status == "signed" and line.record_id.request_id == line.sample_id.request_id
        )
        signed_samples = self & signed_lines.sample_id
        if not signed_samples or (not allow_partial and signed_samples != self):
            raise UserError(
                self.env._("The customer must sign the handover record for each sample before printing its label.")
            )
        received = signed_samples.filtered("received_at")
        if not received or (not allow_partial and received != self):
            raise UserError(
                self.env._(
                    "A label is printed only for a received sample: %s",
                    format_list(self.env, (signed_samples - received).mapped("code")),
                )
            )
        return received

    def _mark_labels_printed(self):
        """Record when the samples' labels were first printed; printing them again keeps that time."""
        self.sudo().filtered(lambda sample: not sample.label_printed_at).write(
            {"label_printed_at": fields.Datetime.now()}
        )
        self.env[MODEL_SAMPLE_PORTION]._split_samples(self.ids)

    def action_receive(self, count, packaging_type, condition, condition_note=None, storage_location=None):
        """Record the physical samples that arrived, what they came in and the condition staff decide on arrival. Only
        a sample in good condition is received; the system rejects an unusable one and puts an insufficient one on
        hold, neither of them received."""
        self._check_receipt_allowed()
        if condition not in RECEIPT_STATUS:
            raise UserError(self.env._("Condition must be good, unusable or insufficient."))
        self._check_arrival(count, packaging_type)
        if condition == "unusable" and not condition_note:
            raise UserError(self.env._("Enter why the sample cannot be tested."))
        if any(sample.status != "expected" for sample in self):
            raise UserError(self.env._("Only an expected sample can be received."))
        unknown = self.filtered(lambda sample: not sample.physical_state)
        if unknown:
            raise UserError(
                self.env._(
                    "Enter whether %s is solid, liquid, gas or semi-solid before receiving it.",
                    ", ".join(code or "" for code in unknown.mapped("code")),
                )
            )
        self._write_receipt(
            {
                "received_count": count,
                "packaging_type_id": _record_id(packaging_type),
                "condition": condition,
                "condition_note": condition_note,
                "storage_location": storage_location,
                "status": RECEIPT_STATUS[condition],
            }
        )
        if condition == "good":
            self._record_receipt()
        elif condition == "insufficient":
            self._tell_department_heads()
            self.request_id._close_counter_reception_if_done()
        elif condition == "unusable":
            self.sudo().test_ids._cancel()
            self.request_id._close_counter_reception_if_done()

    def _record_receipt(self):
        """Record who received the samples and when, the first time they arrive in good condition; their requests and
        testing work follow."""
        receiver = self._current_person()
        unreceived = self.filtered(lambda sample: not sample.received_at)
        if unreceived:
            unreceived._write_receipt({"received_at": fields.Datetime.now(), "received_by_id": receiver.id})
        # Counter-received samples without a signed handover record get a pre-filled draft record automatically.
        for request in self.request_id.sudo():
            unsigned = self.sudo().filtered(
                lambda sample, req=request: sample.request_id == req and not sample._signed_handover_lines()
            )
            if unsigned:
                self.env[MODEL_HANDOVER_RECORD].sudo()._ensure_counter_handover(request, unsigned, receiver=receiver)
            if "sample_received" in request._next_statuses():
                request._set_status("sample_received")
        self.request_id._commit_on_receipt()
        self.request_id._finish_collections()
        self.request_id._close_counter_reception_if_done()

    def _check_arrival(self, count, packaging_type):
        """Refuse a receipt without the number of physical samples that arrived or what they came in."""
        if not count or count < 1:
            raise UserError(self.env._("Enter the number of physical samples received."))
        if not packaging_type:
            raise UserError(self.env._("Choose the packaging the samples arrived in."))

    def action_receive_entered(self):
        for sample in self:
            if not sample.received_count or not sample.packaging_type_id or not sample.condition:
                raise UserError(
                    self.env._(
                        "Enter the number of physical samples received, their packaging and the condition of %s.",
                        sample.code,
                    )
                )
            sample.action_receive(
                sample.received_count,
                sample.packaging_type_id,
                sample.condition,
                sample.condition_note,
                sample.storage_location,
            )

    def _check_receive_more_allowed(self):
        self._check_receipt_allowed()
        if any(sample.status != "on_hold" for sample in self):
            raise UserError(self.env._("Only a sample on hold can receive more sample."))

    def action_receive_more(self, count, packaging_type, storage_location=None):
        self._check_receive_more_allowed()
        self._check_arrival(count, packaging_type)
        vals = {
            "status": "received",
            "received_count": count,
            "packaging_type_id": _record_id(packaging_type),
            "condition": "good",
            "condition_note": False,
        }
        if storage_location is not None:
            vals["storage_location"] = storage_location
        self._write_receipt(vals)
        self._record_receipt()
        # The sample is back, so its collection is done.
        self._open_collection_tasks().write({"status": "done", "done_at": fields.Datetime.now()})
        # A sample collected again after a failed subcontract delivery goes back to testing when its tests had started.
        samples = self.sudo() if self._has_intake_only_access() else self
        samples._follow_tests()

    def action_open_receive_more(self):
        self.ensure_one()
        self.check_access("read")
        self._check_receive_more_allowed()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Receive More"),
            "res_model": MODEL_SAMPLE_RECEIVE_MORE,
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_sample_id": self.id,
                "default_received_count": self.received_count,
                "default_packaging_type_id": self.packaging_type_id.id,
                "default_storage_location": self.storage_location,
            },
        }

    def action_receive_more_entered(self):
        for sample in self:
            if not sample.received_count or not sample.packaging_type_id:
                raise UserError(
                    self.env._("Enter the number of physical samples received for %s and their packaging.", sample.code)
                )
            sample.action_receive_more(sample.received_count, sample.packaging_type_id, sample.storage_location)

    def _received_text(self):
        """The number of physical samples that arrived times what they came in, such as two bottles; empty before any
        arrival."""
        self.ensure_one()
        if not self.received_count:
            return ""
        packaging = self.sudo().packaging_type_id.name
        return f"{self.received_count} × {packaging}" if packaging else str(self.received_count)

    def action_request_recollection(self):
        """The head of a department testing the samples asks for them to be collected again: an insufficient sample on
        hold, or a received one whose delivery to a subcontractor failed, which keeps its lab code, sample tests and
        testing tasks and waits on hold. Each gets a collection task in the queue of sample delivery staff, at the
        customer's address; they claim it and plan its time."""
        person = self._current_person()
        task_type = self.env[MODEL_TASK_TYPE].sudo().search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
        if task_type.route != "role":
            raise UserError(
                self.env._("Route the %s task type to the role of sample delivery staff first.", task_type.name)
            )
        for sample in self:
            if sample.status == "on_hold" and sample.recollection_requested_at:
                raise UserError(self.env._("Collecting %s again is already asked for.", sample.code))
            if not sample._collectable_again():
                raise UserError(
                    self.env._(
                        "Only a sample on hold, or one whose delivery to a subcontractor failed, is collected again: %s",
                        sample.code,
                    )
                )
            if not sample._heads_testing_department():
                raise UserError(
                    self.env._(
                        "Only the head of a department that tests %s asks for it to be collected again.", sample.code
                    )
                )
        self.write(
            {
                "status": "on_hold",
                "recollection_requested_at": fields.Datetime.now(),
                "recollection_requested_by_id": person.id,
            }
        )
        for sample in self.sudo():
            self.env[MODEL_TASK].sudo().create(
                {
                    "type_id": task_type.id,
                    "name": in_every_language(
                        self.env,
                        lambda lang, sample=sample: self.with_context(lang=lang).env._("Collect %s again", sample.code),
                    ),
                    "document_model": MODEL_SAMPLE,
                    "document_id": sample.id,
                    "note": sample.request_id.customer_id.partner_id._display_address(),
                }
            )

    def _heads_testing_department(self):
        """True when the current user heads a department that tests the sample: a department's head is its manager."""
        self.ensure_one()
        return self.env.su or self.env.user in self.sudo()._test_departments().manager_id.user_id

    def _collectable_again(self):
        """True when the sample is on hold after arriving insufficient, or received with a failed subcontract delivery
        that nobody has asked to collect it again after."""
        self.ensure_one()
        if self.status == "on_hold":
            return not self.recollection_requested_at
        return self.status in ("received", "in_department", "testing") and bool(self._failed_deliveries())

    def _failed_deliveries(self):
        """The dispatches of the sample's outsourced tests that were sent and then cancelled, as a failed delivery is,
        after the sample was last asked for again, while no other dispatch takes those tests."""
        self.ensure_one()
        tests = self.sudo().test_ids.filtered(
            lambda test: (
                test.status == "outsourced"
                and not test.dispatch_ids.filtered(lambda dispatch: dispatch.status != "cancelled")
            )
        )
        requested = self.recollection_requested_at
        # A cancelled dispatch no longer changes, so its last change is its cancellation.
        return tests.dispatch_ids.filtered(
            lambda dispatch: (
                bool(dispatch.sent_date)
                and (not requested or bool(dispatch.write_date and dispatch.write_date > requested))
            )
        )

    def _retain(self, report_day):
        """Keep the reported samples whose sample type is kept until the report day plus its retention days."""
        for sample in self.filtered(lambda sample: sample.sample_type_id.is_retained):
            sample.write(
                {
                    "status": "retained",
                    "retained_until": report_day + timedelta(days=sample.sample_type_id.retention_days or 0),
                }
            )

    def action_dispose(self, method=None):
        if any(sample.status == "disposed" for sample in self):
            raise UserError(self.env._("A disposed sample cannot be disposed of again."))
        for sample in self:
            if not sample._disposal_allowed():
                raise UserError(
                    self.env._(
                        "Only a sample that is not kept, whose retention is over or whose test request was cancelled "
                        "can be disposed of: %s",
                        sample.code,
                    )
                )
            if not (method or sample.disposal_note or sample.sample_type_id.disposal_method):
                raise UserError(
                    self.env._("Sample %s needs a disposal method, on the sample or on its sample type.", sample.code)
                )
        person = self._current_person()
        now = fields.Datetime.now()
        for sample in self:
            sample.write(
                {
                    "disposal_note": method or sample.disposal_note or sample.sample_type_id.disposal_method,
                    "disposed_at": now,
                    "disposed_by_id": person.id,
                    "status": "disposed",
                }
            )
        self.env[MODEL_TASK]._close_for_document(self, "dispose")

    def action_attach_photo(self, photo, name="photo.jpg"):
        """The mobile app attaches a photo taken when the sample is collected or received."""
        return self._attach_photo(self._photo_values(photo, name))

    @api.model
    def _attaches_collection_photos(self):
        """Whether the user, who may not edit samples, attaches the photos of the samples they collect or receive."""
        return (
            not self._has_permission("edit")
            and "all" in self._user_scopes("create")
            and self.env.user.has_group(TEST_REQUEST_READER_GROUP)
        )

    def _can_attach_collection_photo(self):
        return self._attaches_collection_photos() and self.status in COLLECTION_PHOTO_STATUSES

    def _attach_photo(self, values, device=None, key=None):
        sample = self
        locks = None
        if self._can_attach_collection_photo():
            self.check_access("read")
            locks = self._check_lock()
            sample = self.sudo()
        else:
            self._check_permission("edit")

        attachments = sample.env[MODEL_IR_ATTACHMENT]
        with self.env.cr.savepoint():
            photo = attachments._create_once(device, key, values) if device else attachments.create(values)
            sample.write({"photo_ids": [Command.link(persisted_id(photo))]})
            if locks:
                locks._own_edits()._release("saved")
        return photo.with_env(self.env)

    def _photo_values(self, photo, name, mimetype=None):
        """The attachment of a photo of the sample."""
        self.ensure_one()
        values = {"name": name, "raw": photo, "res_model": self._name, "res_id": self.id}
        if mimetype:
            values["mimetype"] = mimetype
        return values

    def _disposal_allowed(self):
        self.ensure_one()
        if self.status == "cancelled":
            return True
        if self.status == "reported":
            return not self.sample_type_id.is_retained
        return self._retention_over()

    def _retention_over(self):
        """True when the sample is retained and its last day of retention has come."""
        self.ensure_one()
        return self.status == "retained" and bool(self.retained_until) and self.retained_until <= self._company_today()

    def _tell_department_heads(self):
        for sample in self:
            # The head of a department is its manager.
            heads = sample._test_departments().sudo().manager_id.user_id.partner_id
            self.env["mail.message"].raise_event(
                EVENT_SAMPLE_INSUFFICIENT,
                sample,
                f"sample:{sample.id}:insufficient",
                lambda env, sample=sample: env._("Sample %s arrived insufficient and is on hold.", sample.code),
                subject=sample.code,
                partners=heads,
            )

    def _department_by_test(self):
        self.ensure_one()
        return {test: way.department_id for test, way in self._way_by_test().items()}

    def _way_by_test(self):
        self.ensure_one()
        defaults = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].search(
            [
                ("parameter_id", "in", self.test_ids.parameter_id.ids),
                ("sample_type_id", "=", self.sample_type_id.id),
                ("is_default", "=", True),
                ("parameter_method_id.department_id", "!=", False),
            ]
        )
        default_of = {default.parameter_id.id: default.parameter_method_id for default in defaults}
        # A test keeps to the way the customer accepted, and so to its department; the default way outsources a test
        # accepted on a subcontracted way. A test with neither takes the way the Lab Head routed it to.
        return {
            test: next(
                (
                    way
                    for way in (test.accepted_method_id, default_of.get(test.parameter_id.id), test.parameter_method_id)
                    if way and way.department_id
                ),
                test.accepted_method_id or test.parameter_method_id,
            )
            for test in self.test_ids
        }

    @api.depends("handover_ids.status", "test_ids.parameter_method_id")
    @api.depends_context("lang")
    def _compute_handover_progress(self):
        for sample in self:
            handovers = sample.sudo().handover_ids
            sample.awaiting_handover = bool(sample.sudo()._test_departments() - handovers.department_id)
            delivering = handovers.filtered(lambda handover: handover.status == "delivering")
            departments = format_list(self.env, delivering.department_id.mapped("name")).strip()
            sample.handover_notice = (
                self.env._("Waiting for %s to receive the sample.", departments) if departments else False
            )

    def _test_departments(self):
        self.ensure_one()
        return self.env[MODEL_DEPARTMENT].union(self._department_by_test().values())

    def _departments_to_hand_over(self):
        """The departments that test the sample and have no handover of it yet."""
        self.ensure_one()
        sample = self.sudo()
        return sample._test_departments() - sample.handover_ids.department_id

    def _retention_department(self):
        # The department that keeps the sample: the first it was handed over to.
        self.ensure_one()
        return (self.handover_ids.sorted("id").department_id or self._test_departments())[:1]

    def _link_photos(self):
        for sample in self:
            photos = sample.photo_ids.filtered(
                lambda photo, sample=sample: photo.res_model != sample._name or photo.res_id != sample.id
            )
            if photos:
                photos.write({"res_model": sample._name, "res_id": sample.id})

    def _current_person(self):
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person can do this."))
        return person

    @api.model
    def _company_today(self):
        return datetime.now(ZoneInfo(self.env.company.tz or "UTC")).date()

    @api.model
    def _company_datetime(self, day, hour, minute=0):
        local = datetime.combine(day, time(hour, minute), tzinfo=ZoneInfo(self.env.company.tz or "UTC"))
        return local.astimezone(UTC).replace(tzinfo=None)
