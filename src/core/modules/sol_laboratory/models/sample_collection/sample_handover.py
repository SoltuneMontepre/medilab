from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.scheduling import PLAN_DEFERRED_CONTEXT, PLAN_DEFERRED_TOKEN
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_TEST_CODE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_handover as SampleHandoverBase
else:
    SampleHandoverBase = object

# Fields only scanning the sample's label sets, for the scanner's department.
RECEIPT_FIELDS = frozenset({"received_at", "received_by_id"})
# The statuses of a sample that can be handed over to a department: in the central store, or already held by another
# department that tests it.
HANDOVER_STATUSES = ("received", "in_department", "testing")


# Bàn Giao Tới Phòng Ban
class SampleHandover(models.Model, SampleHandoverBase):
    _name = MODEL_SAMPLE_HANDOVER
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Department Handover"
    _order = "id desc"
    _rec_name = "sample_id"
    _permission_actions = ("read", "create", "edit")

    if not TYPE_CHECKING:
        # The sample handed over.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, ondelete="cascade")
        # The department that receives it.
        department_id = fields.Many2one(MODEL_DEPARTMENT, required=True, ondelete="restrict")
        # When the department received it; empty while it is on its way.
        received_at = fields.Datetime(readonly=True, copy=False)
        # Person in the department who received it.
        received_by_id = fields.Many2one(
            MODEL_PERSON, string="Received By", readonly=True, copy=False, ondelete="restrict"
        )
        # Delivering until the department records its receipt by scanning the label, then received.
        status = fields.Selection(
            [("delivering", "Delivering"), ("received", "Received")],
            compute="_compute_status",
            store=True,
            index=True,
        )

    _sample_department_unique = models.Constraint(
        "UNIQUE(sample_id, department_id)", "This sample is already handed over to this department."
    )
    _department_received_idx = models.Index("(department_id, received_at)")

    @api.depends("received_at")
    def _compute_status(self):
        for handover in self:
            handover.status = "received" if handover.received_at else "delivering"

    @api.model_create_multi
    def create(self, vals_list):
        samples = self.env[MODEL_SAMPLE].sudo().browse([vals["sample_id"] for vals in vals_list])
        blocked = samples.filtered(lambda sample: sample.status not in HANDOVER_STATUSES)
        if blocked:
            raise UserError(
                self.env._(
                    "Only a received sample can be handed over to a department. Not received: %s",
                    format_list(self.env, blocked.mapped("code")),
                )
            )
        if not self.env.su:
            for vals in vals_list:
                for name in RECEIPT_FIELDS:
                    vals.pop(name, None)
                self._check_handover(
                    samples.browse(vals["sample_id"]), self.env[MODEL_DEPARTMENT].browse(vals["department_id"])
                )
        handovers = super().create(vals_list)
        handovers.filtered("received_at")._queue_testing()
        return handovers

    def write(self, vals):
        if not self.env.su:
            if RECEIPT_FIELDS & set(vals):
                raise UserError(self.env._("A department records receiving a sample by scanning its label."))
            if {"sample_id", "department_id"} & set(vals) and any(handover.received_at for handover in self):
                raise UserError(self.env._("A received handover cannot move to another sample or department."))
        result = super().write(vals)
        if "received_at" in vals:
            self.filtered("received_at")._queue_testing()
        return result

    def _queue_testing(self):
        """A sample its department received creates a testing task for each of its tests in that department,
        assigned straight to the receiver when they are authorized for the parameter or left in the queue otherwise."""
        tasks = self.env[MODEL_TASK].sudo()
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION].sudo()
        for handover in self.sudo():
            receiver = handover.received_by_id
            for test, department in handover.sample_id._department_by_test().items():
                if department != handover.department_id or tasks.search_count(
                    [
                        ("type_id.code", "=", SAMPLE_TEST_CODE),
                        ("document_model", "=", MODEL_SAMPLE_TEST),
                        ("document_id", "=", test.id),
                    ]
                ):
                    continue
                task = test.with_context(**{PLAN_DEFERRED_CONTEXT: PLAN_DEFERRED_TOKEN})._open_testing_task(department)
                if task and receiver and authorizations._authorized(receiver, test.parameter_id):
                    task.sudo().write(
                        {
                            "assignee_id": receiver.id,
                            "assigned_by_id": receiver.id,
                            "status": "assigned",
                            "claimed_at": fields.Datetime.now(),
                        }
                    )
        self.env[MODEL_MACHINE_BOOKING]._plan(self.sudo().department_id)

    @api.model
    def _check_handover(self, sample, department):
        """Refuse handing over a sample whose label was never printed, or to a department that tests none of its
        parameters."""
        sample = sample.sudo()
        if not sample.label_printed_at:
            raise UserError(self.env._("Print the label of %s before handing it over.", sample.code))
        if department not in sample._test_departments():
            raise UserError(
                self.env._(
                    "%(department)s tests none of the parameters of %(sample)s.",
                    department=department.sudo().display_name,
                    sample=sample.code,
                )
            )
        if self.sudo().search_count([("sample_id", "=", sample.id), ("department_id", "=", department.id)]):
            raise UserError(
                self.env._(
                    "%(sample)s is already handed over to %(department)s.",
                    sample=sample.code,
                    department=department.sudo().display_name,
                )
            )

    @api.model
    def hand_over(self, sample_ids, department_id):
        """Sample delivery staff hand labelled, received samples over to a department that tests them: one handover
        each, delivering until the department scans the label."""
        department = self.env[MODEL_DEPARTMENT].browse(department_id).exists()
        samples = self.env[MODEL_SAMPLE].browse(sample_ids).exists()
        if not department or not samples:
            raise UserError(self.env._("Choose the samples and the department to hand them over to."))
        return self.create([{"sample_id": sample.id, "department_id": department.id} for sample in samples])

    @api.model
    def hand_over_by_labels(self, codes, department_id):
        """Sample delivery staff hand the samples of the scanned labels over to a department, as hand_over() does. A
        label is a sample's or one of its portions', which only the portion's department takes; several labels of one
        sample give it one handover."""
        department = self.env[MODEL_DEPARTMENT].browse(department_id).exists()
        if not department or not codes:
            raise UserError(self.env._("Choose the samples and the department to hand them over to."))
        samples = self.env[MODEL_SAMPLE]
        for code in codes:
            sample, portion = samples._search_by_label(code)
            if not sample:
                raise UserError(self.env._("No sample has the lab code %s.", code))
            self._check_portion_department(portion, department)
            samples |= sample
        return self.hand_over(samples.ids, department.id)

    @api.model
    def _check_portion_department(self, portion, department):
        """Refuse a portion's label scanned for a department other than the portion's."""
        if portion and portion.department_id != department:
            raise UserError(
                self.env._(
                    "%(portion)s is the portion of %(department)s.",
                    portion=portion.code,
                    department=portion.department_id.display_name,
                )
            )

    @api.model
    def receive_by_label(self, code):
        handover = self._by_label(code)
        handover._record_department_receipt()
        return handover

    @api.model
    def _by_label(self, code):
        """The handover of the sample whose label, or whose portion's label, was scanned to the scanner's department."""
        sample, portion = self.env[MODEL_SAMPLE]._search_by_label(code)
        if not sample:
            raise UserError(self.env._("No sample has the lab code %s.", code))
        person = self.env[MODEL_PERSON]._current()
        if not person or not person.department_id:
            raise UserError(self.env._("You are not in a department that receives samples."))
        self._check_portion_department(portion, person.department_id)
        handover = self.search(
            [("sample_id", "=", sample.id), ("department_id", "=", person.department_id.id)], limit=1
        )
        if not handover:
            raise UserError(
                self.env._(
                    "%(sample)s has no handover to %(department)s.",
                    sample=sample.code,
                    department=person.department_id.name,
                )
            )
        return handover

    def _record_department_receipt(self):
        """Record that the current person's department received the sample; receiving it again keeps the first
        receipt."""
        self.ensure_one()
        person = self.env[MODEL_PERSON]._current()
        if not person or self.sudo().department_id != person.department_id:
            raise UserError(
                self.env._(
                    "Only a person of %(department)s records that it received %(sample)s.",
                    department=self.sudo().department_id.display_name,
                    sample=self.sudo().sample_id.code,
                )
            )
        if self.received_at:
            return
        self.check_access("write")
        self.sudo().write({"received_at": fields.Datetime.now(), "received_by_id": person.id})
        # The first department that receives the sample holds it.
        sample = self.sudo().sample_id
        if sample.status == "received":
            sample.status = "in_department"
