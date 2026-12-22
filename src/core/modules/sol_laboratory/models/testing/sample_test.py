from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_LOCK_MIXIN,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TASK,
    MODEL_TEST_PARAMETER,
    MODEL_TEST_RESULT,
    MODEL_TESTING_METHOD_STEP,
)
from odoo.addons.sol_laboratory.constants.tasks import APPROVE_ACTION, SAMPLE_RECEIVED_TRIGGER, TESTING_ACTION
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_TEST_ACTION
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestBase
else:
    SampleTestBase = object

# The statuses of a test still open for work: it can be measured, scheduled or cancelled.
OPEN_STATUSES = ("waiting", "assigned", "testing")
# The statuses of a sample while results can be entered for its tests and they can be sent to a subcontractor: from when
# the laboratory received it, not while it is expected, being collected or on hold.
OPEN_SAMPLE_STATUSES = ("received", "in_department", "testing")
# The statuses of a sample test while a result can be entered for it: open, or sent to a subcontractor.
MEASURABLE_STATUSES = (*OPEN_STATUSES, "outsourced")
FINISHED_STATUSES = ("approved", "cancelled")


# Chỉ Tiêu Của Mẫu
class SampleTest(models.Model, SampleTestBase):
    _name = MODEL_SAMPLE_TEST
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_AUDIT_MIXIN]
    _audit_children = ("booking_ids", "result_ids", "step_log_ids")
    _description = "Sample Test"
    _order = "sample_id, id"
    _rec_name = "parameter_id"
    _rec_names_search = ("sample_id.code", "parameter_id")
    # A sample test is cancelled, never archived or deleted.
    _permission_actions = ("read", "create", "edit")
    # The Medilab Mobile screen that opens it.
    _mobile_screen = "sample_test"

    if not TYPE_CHECKING:
        # The sample tested.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, ondelete="cascade", index=True)
        # The parameter tested.
        parameter_id = fields.Many2one(MODEL_TEST_PARAMETER, required=True, ondelete="restrict", index=True)
        # How many times the parameter is tested on the sample; at least 1.
        quantity = fields.Integer(required=True, default=1)
        # Where the test is in its lifecycle.
        status = fields.Selection(
            [
                ("waiting", "Waiting"),
                ("assigned", "Assigned"),
                ("testing", "Testing"),
                ("outsourced", "Outsourced"),
                ("result_entered", "Result Entered"),
                ("approved", "Approved"),
                ("cancelled", "Cancelled"),
            ],
            required=True,
            default="waiting",
            readonly=True,
            copy=False,
            index=True,
        )
        # The way of testing chosen for it; empty until the scheduler or the laboratory chooses.
        parameter_method_id = fields.Many2one(
            MODEL_PARAMETER_METHOD,
            string="Way of Testing",
            ondelete="restrict",
            index=True,
            domain="[('parameter_id', '=', parameter_id)]",
        )
        # True while the test's way is in-house and a line of an active certificate valid that day covers its method,
        # its parameter and its sample's type or one of that type's ancestors. Approving or cancelling the test keeps the
        # mark it had then.
        is_accredited = fields.Boolean(string="Accredited", default=False, readonly=True, copy=False)
        # The way of testing the customer accepted on the order's quotation; the test keeps to it. Empty for a test the
        # laboratory chooses the way of.
        accepted_method_id = fields.Many2one(
            MODEL_PARAMETER_METHOD, string="Accepted Way of Testing", readonly=True, ondelete="restrict"
        )
        # True when no machine can finish the test before its due date, so the scheduler suggests outsourcing it.
        outsourcing_suggested = fields.Boolean(readonly=True, copy=False, index=True)
        # Why the head of department outsourced the test straight away instead of from an outsourcing suggestion.
        emergency_outsource_reason = fields.Text(readonly=True, copy=False)
        # The person who sent the test to a subcontractor, who is given the task to review its result.
        outsourced_by_id = fields.Many2one(
            MODEL_PERSON, string="Outsourced By", readonly=True, copy=False, ondelete="set null"
        )
        # The department of that person, which approves the subcontractor's result; empty for the Lab Head.
        outsourced_by_department_id = fields.Many2one(
            MODEL_DEPARTMENT, string="Outsourcing Department", readonly=True, copy=False, ondelete="set null"
        )
        # Machine bookings for the test.
        booking_ids = fields.One2many(MODEL_MACHINE_BOOKING, "sample_test_id", string="Bookings")
        # Results of the test, the latest entered first.
        result_ids = fields.One2many(MODEL_TEST_RESULT, "sample_test_id", string="Results")
        # The way of testing chosen for it, or its sample type's default while none is chosen.
        way_id = fields.Many2one(MODEL_PARAMETER_METHOD, string="Effective Way of Testing", compute="_compute_way_id")
        # The latest result's value with its unit; empty before a result is entered.
        result_display = fields.Char(string="Result", compute="_compute_result_display")
        # The regulation limit the latest result is compared with; empty without one.
        result_limit = fields.Char(string="Regulation Limit", compute="_compute_result_display")
        # True when the latest result is outside its regulation limit.
        result_outside_limit = fields.Boolean(compute="_compute_result_display")
        # Why the test was cancelled, such as the parameter cannot be tested on this sample.
        cancel_reason = fields.Text(readonly=True, copy=False)
        # Head of department who cancelled the test.
        cancelled_by_id = fields.Many2one(
            MODEL_PERSON, string="Cancelled By", readonly=True, copy=False, ondelete="restrict"
        )
        # When the test was cancelled.
        cancelled_at = fields.Datetime(readonly=True, copy=False)
        # When the test's result was first approved; empty until then, and kept when the result is sent back or
        # corrected.
        first_approved_at = fields.Datetime(readonly=True, copy=False)
        # The parameter's subcontracted ways of testing on the sample's type whose subcontractor can be chosen and is not
        # the test's customer.
        subcontracted_method_ids = fields.Many2many(
            MODEL_PARAMETER_METHOD, string="Subcontracted Ways", compute="_compute_subcontracted_method_ids"
        )
        # The subcontracted ways the test may be outsourced through, shown as the alternatives of an outsourcing
        # suggestion: those with the method the customer accepted, when there is one, since another method needs a
        # revised quotation the customer accepts.
        outsourcing_method_ids = fields.Many2many(
            MODEL_PARAMETER_METHOD, string="Agreed Subcontracted Ways", compute="_compute_subcontracted_method_ids"
        )
        # True when the current person belongs to the department the test belongs to, that of its testing task or,
        # before it has one, of its way of testing, which may outsource it straight away; the Lab Head belongs to every
        # department.
        tested_by_my_department = fields.Boolean(compute="_compute_tested_by_my_department")
        # True when the head may move the outsourced test to another subcontractor: no dispatch holds it, such as after
        # its dispatch was cancelled.
        can_move_subcontractor = fields.Boolean(compute="_compute_can_move_subcontractor")
        # True when a result can be entered for the test now.
        can_enter_result = fields.Boolean(compute="_compute_can_enter_result")
        # True when the current person can cancel the test: it is open and they are the Lab Head or their department
        # tests it.
        can_cancel = fields.Boolean(compute="_compute_can_cancel")
        # The subcontractor that tests it; empty when the laboratory tests it in-house.
        subcontractor_id = fields.Many2one(related="parameter_method_id.subcontractor_id")
        # The unit results of its way of testing are expressed in on the sample's type.
        unit_id = fields.Many2one(MODEL_MEASUREMENT_UNIT, compute="_compute_unit")
        # Steps of the testing method of its way of testing, which the tester follows.
        method_step_ids = fields.Many2many(
            MODEL_TESTING_METHOD_STEP, compute="_compute_method_step_ids", string="Method Steps"
        )
        # Dispatches that send the test to a subcontractor.
        dispatch_ids = fields.Many2many(
            MODEL_SUBCONTRACT_DISPATCH,
            "medilab_subcontract_dispatch_test_rel",
            "sample_test_id",
            "dispatch_id",
            string="Dispatches",
            readonly=True,
        )
        # The way of testing of the slot the department's plan proposes for the test.
        recommended_method_id = fields.Many2one(MODEL_PARAMETER_METHOD, compute="_compute_recommendation")
        # The machine of the proposed slot; empty when the way needs none.
        recommended_machine_id = fields.Many2one(MODEL_MACHINE, compute="_compute_recommendation")
        # Start of the proposed slot.
        recommended_start = fields.Datetime(compute="_compute_recommendation")
        # End of the proposed slot.
        recommended_end = fields.Datetime(compute="_compute_recommendation")
        # How many samples the proposed slot's interval holds.
        recommended_run_size = fields.Integer(compute="_compute_recommendation")
        # The start the proposed slot had before the plan last moved it; empty when it has not moved since.
        recommended_previous_start = fields.Datetime(compute="_compute_recommendation")

    _quantity_positive = models.Constraint("CHECK(quantity >= 1)", "A parameter is tested at least once on a sample.")

    @api.depends("parameter_id", "sample_id.code")
    @api.depends_context("lang")
    def _compute_display_name(self):
        # Named after its sample's lab code and its parameter in each reader's language, so a notice written for
        # several readers names it in each one's own and says which sample it is.
        for test in self:
            code = test.sudo().sample_id.code
            parameter = test.parameter_id.display_name
            test.display_name = f"{code} · {parameter}" if code else parameter

    @api.model_create_multi
    def create(self, vals_list):
        tests = super().create(vals_list)
        tests._refresh_accreditation()
        return tests

    def _document_code(self):
        """A push and Medilab Mobile name a sample test by its sample's lab code."""
        return self.sample_id.code

    def write(self, vals):
        if "dispatch_ids" in vals and not self.env.su:
            raise UserError(self.env._("Add a sample test to a dispatch, or take it out, on the dispatch."))
        if "is_accredited" in vals and not self.env.su:
            raise UserError(self.env._("Accreditation is computed from certificates; it cannot be set by hand."))
        if "accepted_method_id" in vals:
            raise UserError(self.env._("The accepted way of testing changes only through a revised quotation."))
        if vals.get("status") in FINISHED_STATUSES:
            # The mark is kept from now on, so it is worked out on the day the test is finished.
            self._refresh_accreditation()
        result = super().write(vals)
        if {"parameter_id", "parameter_method_id", "sample_id"} & set(vals):
            self._refresh_accreditation()
        if "parameter_method_id" in vals:
            # The tests of a dispatch go to its subcontractor, whichever side changes.
            self.sudo().dispatch_ids.filtered(lambda dispatch: dispatch.status != "cancelled")._check_sample_tests()
        return result

    def _refresh_accreditation(self):
        """Work out again whether the tests still open are accredited; finished tests keep their mark."""
        tests = self.sudo().filtered(lambda test: test.status not in FINISHED_STATUSES)
        keys = {
            test: (test.parameter_method_id.method_id.id, test.parameter_id.id, test.sample_id.sample_type_id.id)
            for test in tests
            if test.parameter_method_id and not test.parameter_method_id.subcontractor_id
        }
        covered = self.env[MODEL_ACCREDITATION_SCOPE_LINE]._covered(set(keys.values()))
        for accredited in (True, False):
            changed = tests.filtered(
                lambda test, accredited=accredited: (
                    (keys.get(test) in covered) == accredited and test.is_accredited != accredited
                )
            )
            if changed:
                changed.write({"is_accredited": accredited})

    @api.model
    def _finished_statuses(self):
        """The statuses in which a test keeps its accreditation mark."""
        return FINISHED_STATUSES

    @api.model
    def _refresh_accreditation_of_methods(self, methods):
        # Tests done in a way that was archived since are still open.
        self.sudo().with_context(active_test=False).search(
            [
                ("parameter_method_id.method_id", "in", methods.ids),
                ("status", "not in", FINISHED_STATUSES),
            ]
        )._refresh_accreditation()

    @api.constrains("parameter_method_id", "sample_id")
    def _check_way_applies(self):
        for test in self.filtered("parameter_method_id"):
            sample_type = test.sudo().sample_id.sample_type_id
            if not test.parameter_method_id.sudo()._applicability(sample_type):
                raise ValidationError(
                    self.env._(
                        "%(way)s does not apply to %(sample_type)s.",
                        way=test.parameter_method_id.display_name,
                        sample_type=sample_type.display_name,
                    )
                )

    @api.constrains("parameter_method_id", "accepted_method_id")
    def _check_accepted_way(self):
        # Who tests it, a department or a subcontractor, is internal; the method is what the customer accepted.
        for test in self.filtered("accepted_method_id"):
            accepted = test.accepted_method_id
            way = test.parameter_method_id
            if way.parameter_id != accepted.parameter_id or way.method_id != accepted.method_id:
                raise ValidationError(
                    self.env._(
                        "%(parameter)s is tested with %(method)s, the method the customer accepted; another method "
                        "needs a revised quotation.",
                        parameter=test.parameter_id.display_name,
                        method=accepted.method_id.display_name,
                    )
                )

    @api.constrains("parameter_method_id")
    def _check_not_outsourced_to_customer(self):
        for test in self.sudo().filtered("parameter_method_id.subcontractor_id"):
            customer = test.sample_id.request_id.customer_id
            if test.parameter_method_id._performed_by(customer.partner_id):
                raise ValidationError(
                    self.env._(
                        "%(test)s is a test of %(customer)s's own request, so it cannot go to %(customer)s as a "
                        "subcontractor.",
                        test=test.display_name,
                        customer=customer.display_name,
                    )
                )

    @api.depends("parameter_method_id", "parameter_id", "sample_id.sample_type_id")
    def _compute_way_id(self):
        for test in self:
            test.way_id = test.parameter_method_id or (
                test.parameter_id._default_way(test.sudo().sample_id.sample_type_id) if test.parameter_id else False
            )

    @api.depends(
        "result_ids.value_display",
        "result_ids.result_kind",
        "result_ids.is_replaced",
        "result_ids.limit_display",
        "result_ids.outside_limit",
    )
    def _compute_result_display(self):
        for test in self:
            result = test.result_ids.filtered(lambda line: not line.is_replaced)[:1]
            value = result.value_display
            unit = (result.unit_id.name or test.unit_id.name) if result and result._shows_unit() else False
            test.result_display = value and " ".join(part for part in (value, unit) if part)
            test.result_limit = result.limit_display
            test.result_outside_limit = result.outside_limit

    @api.depends("parameter_method_id", "sample_id.sample_type_id")
    def _compute_unit(self):
        for test in self:
            test.unit_id = (
                test.parameter_method_id._applicability(test.sudo().sample_id.sample_type_id).unit_id
                if test.parameter_method_id
                else False
            )

    @api.depends(
        "parameter_method_id", "booking_ids.method_id", "booking_ids.status", "parameter_id", "sample_id.sample_type_id"
    )
    def _compute_method_step_ids(self):
        # Steps are master data every internal user reads; only the hop to the method runs as superuser.
        steps = self.env[MODEL_TESTING_METHOD_STEP]
        for test in self:
            test.method_step_ids = steps.browse(test._steps_method().step_ids.ids)

    def _steps_method(self):
        """The testing method whose steps the test follows: that of its way of testing, or, before a way is chosen, the
        method its open booking books, and without one that of its sample type's default way."""
        self.ensure_one()
        test = self.sudo()
        return test.parameter_method_id.method_id or test.booking_ids._open().method_id[:1] or test.way_id.method_id

    def _compute_subcontracted_method_ids(self):
        for test in self:
            # Only ways that explicitly apply to the sample's type are offered.
            sample = test.sudo().sample_id
            customer = sample.request_id.customer_id.partner_id
            test.subcontracted_method_ids = test.parameter_id.method_ids.filtered(
                lambda way, sample=sample, customer=customer: (
                    way.subcontractor_id._can_be_chosen()
                    and bool(way._applicability(sample.sample_type_id))
                    and not way._performed_by(customer)
                )
            )
            accepted = test.accepted_method_id
            test.outsourcing_method_ids = (
                test.subcontracted_method_ids.filtered(
                    lambda way, accepted=accepted: way.method_id == accepted.method_id
                )
                if accepted
                else test.subcontracted_method_ids
            )

    @api.depends_context("uid")
    def _compute_tested_by_my_department(self):
        lab_head = self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        person = self.env[MODEL_PERSON]._current()
        for test in self:
            test.tested_by_my_department = lab_head or test._tested_by_department_of(person)

    @api.depends(
        "status",
        "sample_id.status",
        "dispatch_ids.status",
        "result_ids.is_reported",
        "result_ids.status",
    )
    def _compute_can_enter_result(self):
        for test in self:
            test.can_enter_result = not test._result_refusal()

    @api.depends_context("uid")
    @api.depends("status")
    def _compute_can_cancel(self):
        person = self.env[MODEL_PERSON]._current()
        for test in self:
            test.can_cancel = test.status in OPEN_STATUSES and test._cancels(person)

    @api.depends("status", "dispatch_ids.status")
    def _compute_can_move_subcontractor(self):
        for test in self:
            test.can_move_subcontractor = test.status == "outsourced" and not test._active_dispatches()

    def _active_dispatches(self):
        return self.sudo().dispatch_ids.filtered(lambda dispatch: dispatch.status != "cancelled")

    def _result_refusal(self):
        """Why no result can be entered for the test now; empty when one can. A test the laboratory measures takes
        results only from the person who claimed its testing task, or from the Lab Head. An outsourced test takes results
        once its subcontractor received its dispatch, while no reported result awaits approval or is approved."""
        self.ensure_one()
        test = self.sudo()
        if test.status not in MEASURABLE_STATUSES or test.sample_id.status not in OPEN_SAMPLE_STATUSES:
            return self.env._(
                "A result is entered only for a received sample while %s is waiting, assigned, in testing "
                "or outsourced.",
                test.display_name,
            )
        if test.status != "outsourced":
            assignee = test._testing_task().assignee_id
            if (
                self.env.su
                or (assignee and assignee == self.env[MODEL_PERSON]._current())
                or self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
            ):
                return ""
            return self.env._("Claim the testing task of %s before entering its result.", test.display_name)
        if not test.dispatch_ids.filtered(lambda dispatch: dispatch.status == "received"):
            return self.env._(
                "%s is entered once its subcontractor received the dispatch that holds it.", test.display_name
            )
        return ""

    def _comparison_requested(self):
        """Whether its results are assessed against the sample's regulation: the regulation limits its parameter on some
        sample type. An empty test has none."""
        return self.parameter_id in self.sudo().sample_id.regulation_id.limit_ids.parameter_id

    def _proposed_booking(self):
        """The test's proposed booking that has a slot in its department's plan."""
        self.ensure_one()
        return self.sudo().booking_ids.filtered(
            lambda booking: booking.status == "proposed" and bool(booking.starts_at)
        )[:1]

    def _compute_recommendation(self):
        for test in self:
            proposal = test._proposed_booking() if test.status in OPEN_STATUSES else None
            if not proposal:
                test.recommended_method_id = False
                test.recommended_machine_id = False
                test.recommended_start = False
                test.recommended_end = False
                test.recommended_run_size = 0
                test.recommended_previous_start = False
                continue
            test.recommended_method_id = proposal._proposed_way()
            test.recommended_machine_id = proposal.machine_id
            test.recommended_start = proposal.starts_at
            test.recommended_end = proposal.ends_at
            test.recommended_run_size = len(proposal._run_samples())
            test.recommended_previous_start = proposal.previous_start

    def action_open(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(SAMPLE_TEST_ACTION)
        action.update({"res_id": self.id, "view_mode": "form", "views": [(False, "form")]})
        return action

    def _testing_task(self):
        self.ensure_one()
        return self.env[MODEL_TASK]._system_tasks_of(self, TESTING_ACTION)[:1]

    def _open_testing_task(self, department, note: str | bool = False):
        """Put a testing task for the test in the queue of the department that does the work."""
        self.ensure_one()
        return self.env[MODEL_TASK]._create_for_event(
            SAMPLE_RECEIVED_TRIGGER,
            document=self,
            department=department,
            deadline=self.due_date,
            name=self._testing_task_name(),
            note=note,
        )

    def _testing_task_name(self):
        """The name of the test's testing task in every language: its sample's lab code and its parameter."""
        self.ensure_one()
        return in_every_language(
            self.env, lambda lang: f"{self.sample_id.code}: {self.parameter_id.with_context(lang=lang).display_name}"
        )

    @api.model
    def _follow_assignment(self, tasks):
        """A test not started yet is assigned while its testing task has a person, and waits while it is in a queue. A
        corrected result not sent yet is entered by the person its testing task goes to."""
        for task in tasks.sudo().filtered_domain(self.env[MODEL_TASK]._testing_domain()):
            test = self.sudo().browse(task.document_id)
            if test.status in ("waiting", "assigned"):
                test.status = "assigned" if task.assignee_id else "waiting"
            test.result_ids._follow_corrector(task.assignee_id)

    def _latest_testing_task(self):
        """The test's latest testing task, finished or not."""
        self.ensure_one()
        domain = self.env[MODEL_TASK]._testing_domain() & Domain("document_id", "=", self.id)
        return self.env[MODEL_TASK].sudo().search(domain, order="id desc", limit=1)

    def _tested_by(self):
        """The department of the test's latest testing task, finished or not."""
        return self._latest_testing_task().department_id

    def _testing_department(self):
        """The department the test belongs to, which approves its results: that of its latest testing task, or before it
        has one, such as when it was outsourced before a department received its sample, that of the way of testing the
        customer accepted, of the default in-house way of its parameter on the sample's type, or of the in-house way the
        Lab Head routed it to. Empty when none of them has a department."""
        self.ensure_one()
        test = self.sudo()
        return test._tested_by() or test.sample_id._department_by_test()[test]

    def _reopen_testing_task(self):
        """Give the test's latest testing task back to its assignee, or to its queue, once it was done."""
        task = self._latest_testing_task()
        if task.status == "done":
            task.write({"status": "assigned" if task.assignee_id else "open", "done_at": False})

    def action_approve_booking(self):
        """Approve each current proposed slot, recalculating the plan only when its proposal is missing or stale. A slot
        of the assignee that was taken meanwhile is not approved: the plan proposes a new one for the head to check."""
        moved = self.browse()
        for test in self:
            task = test._testing_task()
            if test.sudo().booking_ids.filtered(lambda booking: booking.status in ("scheduled", "in_progress")):
                raise UserError(self.env._("%s is already holding a machine.", test.display_name))
            if not task.assignee_id:
                raise UserError(self.env._("Assign %s to a person before approving its booking.", test.display_name))
            proposal = test._proposed_booking()
            seen = (
                (proposal, proposal.starts_at, proposal.machine_id)
                if proposal and proposal.ends_at and proposal.person_id == task.assignee_id
                else None
            )
            if (
                not test._awaits_plan()
                or not proposal
                or not proposal.ends_at
                or proposal.task_id != task
                or proposal.person_id != task.assignee_id
                or proposal.department_id != task.department_id
                or not proposal._proposed_slot_is_available()
            ):
                self.env[MODEL_MACHINE_BOOKING]._plan(task.sudo().department_id)
                proposal = test._proposed_booking()
            if seen and seen != (proposal, proposal.starts_at, proposal.machine_id):
                moved |= test
                continue
            if not proposal or not proposal.ends_at:
                raise UserError(self.env._("No machine can finish %s before its due date.", test.display_name))
            proposal.with_env(self.env).action_approve()
        if moved:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": self.env._(
                        "The proposed slot of %s was taken meanwhile. Check the new proposed slot and approve it again.",
                        format_list(self.env, moved.mapped("display_name")),
                    ),
                    "next": {"type": "ir.actions.client", "tag": "soft_reload"},
                },
            }
        return True

    def action_enter_result(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": MODEL_TEST_RESULT,
            "views": [(False, "form")],
            "context": {"default_sample_test_id": self.id},
        }

    def action_open_outsource(self):
        """Open Outsource the Test from a row of the sample's tests."""
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_sample_test_outsource")
        action["context"] = {"default_sample_test_id": self.id}
        return action

    def action_open_machine_calendar(self):
        """Open the machine bookings calendar filtered to this test's machine(s)."""
        self.ensure_one()
        machines = self.booking_ids.mapped("machine_id")
        domain = [("machine_id", "in", machines.ids)] if machines else [("sample_test_id", "=", self.id)]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Machine Calendar"),
            "res_model": MODEL_MACHINE_BOOKING,
            "view_mode": "calendar,list,form",
            "domain": domain,
            "target": "current",
        }

    def _accept_outsourcing(self, way):
        """Send a test suggested for outsourcing to the subcontractor of the way of testing."""
        self.ensure_one()
        self._check_permission("edit")
        if not self.outsourcing_suggested or self.status not in OPEN_STATUSES:
            raise UserError(self.env._("%s is not suggested for outsourcing.", self.display_name))
        self._check_no_result()
        self._check_sample_in_laboratory()
        return self._send_to_subcontractor(way)

    def _check_no_result(self):
        """A test is sent to a subcontractor only before any result is entered for it."""
        if self.sudo().result_ids:
            raise UserError(self.env._("%s already has a result, so it cannot be outsourced.", self.display_name))

    def _check_sample_in_laboratory(self):
        """A test is sent to a subcontractor only once the laboratory holds its sample."""
        if self.sudo().sample_id.status not in OPEN_SAMPLE_STATUSES:
            raise UserError(
                self.env._(
                    "%s is outsourced only once its sample has reached the laboratory, not while it is expected, "
                    "being collected or on hold.",
                    self.display_name,
                )
            )

    def _outsource_now(self, way, reason):
        """The department testing a waiting, assigned or started test without a result whose sample the laboratory holds,
        or the Lab Head, sends it to the subcontractor of the way of testing straight away in an emergency, with a reason,
        without an outsourcing suggestion."""
        self.ensure_one()
        if not ((reason or "").strip()):
            raise UserError(self.env._("Give a reason for outsourcing the test straight away."))
        self._check_permission("edit")
        if self.status not in OPEN_STATUSES:
            raise UserError(
                self.env._(
                    "Only a sample test that is waiting, assigned or in testing can be outsourced straight away: %s",
                    self.display_name,
                )
            )
        self._check_no_result()
        self._check_sample_in_laboratory()
        if not self.tested_by_my_department:
            raise UserError(
                self.env._("Only the department testing %s can outsource it straight away.", self.display_name)
            )
        return self._send_to_subcontractor(way, reason)

    def _move_to_subcontractor(self, way):
        """The head moves an outsourced test that no dispatch holds, such as after its dispatch was cancelled, to another
        subcontracted way with the same method; it joins that subcontractor's draft dispatch."""
        self.ensure_one()
        self._check_permission("edit")
        if not self.can_move_subcontractor:
            raise UserError(
                self.env._(
                    "Only an outsourced sample test that no dispatch holds can move to another subcontractor: %s",
                    self.display_name,
                )
            )
        return self._send_to_subcontractor(way, self.emergency_outsource_reason)

    def action_new_dispatch(self):
        """Create a draft dispatch for an outsourced test that no active dispatch holds, and open it."""
        self.ensure_one()
        self._check_permission("edit")
        if self.status != "outsourced" or not self.subcontractor_id:
            raise UserError(self.env._("%s is not outsourced to a subcontractor.", self.display_name))
        if self._active_dispatches():
            raise UserError(self.env._("%s is already in an active dispatch.", self.display_name))
        dispatch = self.env[MODEL_SUBCONTRACT_DISPATCH].create(
            {
                "subcontractor_id": self.subcontractor_id.id,
                "sample_test_ids": [Command.link(persisted_id(self))],
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": dispatch._name,
            "res_id": dispatch.id,
            "views": [(False, "form")],
        }

    def _cancels(self, person):
        """True when the person is the Lab Head or belongs to the department of the test's testing task."""
        return self.env[MODEL_MACHINE_BOOKING]._is_lab_head() or self._tested_by_department_of(person)

    def _tested_by_department_of(self, person):
        """True when the person belongs to the department the test belongs to."""
        self.ensure_one()
        department = self._testing_department()
        return bool(person and department and department == person.department_id)

    def _send_to_subcontractor(self, way, emergency_reason: str | bool = False):
        """The test leaves the machine queue and joins the draft dispatch to the subcontractor of the way of testing,
        which is returned. The reason is kept when the test is outsourced straight away."""
        self.ensure_one()
        if way in self.subcontracted_method_ids and way not in self.outsourcing_method_ids:
            raise UserError(
                self.env._(
                    "%(way)s tests %(test)s with another method than the one the customer accepted; outsourcing "
                    "through it needs a revised quotation the customer accepts.",
                    way=way.display_name,
                    test=self.display_name,
                )
            )
        if way not in self.outsourcing_method_ids:
            raise UserError(
                self.env._(
                    "%(way)s is not a subcontracted way of testing %(test)s whose subcontractor can be chosen for it.",
                    way=way.display_name,
                    test=self.display_name,
                )
            )
        outsourcer = self.env[MODEL_PERSON]._current()
        outsourcing_department = self._outsourcing_department(outsourcer)
        test = self.sudo()
        test.write(
            {
                "parameter_method_id": way.id,
                "outsourcing_suggested": False,
                "emergency_outsource_reason": emergency_reason,
                "outsourced_by_id": outsourcer.id,
                "outsourced_by_department_id": outsourcing_department.id,
            }
        )
        if test.status != "outsourced":
            test._progress("outsourced")
            # Once outsourced, the test leaves its department's plan, and a measurement it started ends unrecorded.
            test._release_bookings()
            test._end_measurements()
        # The subcontractor or a lab QA enters its result, so no in-house testing task stays open; the test still
        # belongs to the department of its latest testing task, or of its accepted or default way without one.
        self.env[MODEL_TASK]._cancel_for_document(test, TESTING_ACTION)
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH]
        dispatch = dispatches.search(
            [("subcontractor_id", "=", way.subcontractor_id.id), ("status", "=", "draft")], order="id", limit=1
        ) or dispatches.create({"subcontractor_id": way.subcontractor_id.id})
        dispatch.sample_test_ids = [Command.link(persisted_id(self))]
        return dispatch

    def _outsourcing_department(self, person):
        """The laboratory department of the person sending the test out; none for the Lab Head, whose outsourced test
        is approved by the department it belongs to."""
        if self.env[MODEL_MACHINE_BOOKING]._is_lab_head():
            return self.env[MODEL_DEPARTMENT]
        department = person.department_id.sudo()
        while department.parent_id:
            department = department.parent_id
        return department

    def action_cancel(self, reason):
        """The Lab Head or the department doing the tests cancels them with a reason; the report leaves them out."""
        if not ((reason or "").strip()):
            raise UserError(self.env._("Give a reason for cancelling the test."))
        self._check_permission("edit")
        person = self.env[MODEL_PERSON]._current()
        for test in self:
            if test.status not in OPEN_STATUSES:
                raise UserError(
                    self.env._(
                        "Only a waiting, assigned or testing sample test can be cancelled: %s", test.display_name
                    )
                )
            if not test._cancels(person):
                raise UserError(
                    self.env._("Only the Lab Head or the department testing %s can cancel it.", test.display_name)
                )
        tests = self.sudo()
        tests.write({"cancel_reason": reason, "cancelled_by_id": person.id, "cancelled_at": fields.Datetime.now()})
        tests._cancel()

    def _cancel(self):
        """Cancel the open tests and the outsourced ones without an approved result. A draft dispatch drops them; a
        sent or received one keeps them, shown as cancelled, and takes no more results for them."""
        tests = self.filtered(
            lambda test: (
                test.status in OPEN_STATUSES
                or test.status == "outsourced"
                or (test.status == "result_entered" and bool(test.subcontractor_id))
            )
        )
        for dispatch in tests._active_dispatches().filtered(lambda dispatch: dispatch.status == "draft"):
            dispatch.sample_test_ids = [Command.unlink(persisted_id(test)) for test in tests & dispatch.sample_test_ids]
        # A test cancelled with its sample or request has no reason of its own, but still the time it was cancelled.
        tests.filtered(lambda test: not test.cancelled_at).cancelled_at = fields.Datetime.now()
        tests.status = "cancelled"
        tests._active_dispatches()._notify_tests_cancelled(tests)
        self.env[MODEL_TASK]._cancel_for_document(tests, TESTING_ACTION)
        # A result of a cancelled test no longer waits for approval.
        self.env[MODEL_TASK]._cancel_for_document(tests.sudo().result_ids, APPROVE_ACTION)
        tests._release_bookings()
        tests.sample_id._follow_tests()

    def _release_bookings(self):
        """The tests leave the machines: their bookings not started are cancelled and their departments' plans
        recalculated. A measurement already started keeps its place on the machine until its end."""
        bookings = self.sudo().booking_ids._open().filtered(lambda booking: booking.status != "in_progress")
        if bookings:
            bookings._set({"status": "cancelled"})
            bookings._plan(bookings.department_id)

    def _end_measurements(self):
        """End the measurements of the tests in progress, which frees their machines from now on. Nothing measured is
        recorded: the tests have no result."""
        bookings = self.sudo().booking_ids.filtered(lambda booking: booking.status == "in_progress")
        if bookings:
            bookings._set({"status": "done"})
            bookings._plan(bookings.department_id)

    def _work_status(self):
        """The status of the test while it is worked on: by the laboratory, or by the subcontractor of its way."""
        self.ensure_one()
        return "outsourced" if self.subcontractor_id else "testing"

    def _start(self):
        """The first measurement starts the test, and with it its sample and test request."""
        self.sudo().filtered(lambda test: test.status in ("waiting", "assigned"))._progress("testing")

    def _progress(self, status):
        tests = self.sudo()
        tests.status = status
        if status == "approved":
            # The first approval stays: the lab head sending the result back or a correction does not move it.
            tests.filtered(lambda test: not test.first_approved_at).first_approved_at = fields.Datetime.now()
        # Submitting the result is the tester's work done; approving it is the head's.
        if status in ("result_entered", "approved"):
            self.env[MODEL_TASK]._close_for_document(tests, TESTING_ACTION)
        tests.sample_id._follow_tests()

    def _in_use_domain(self):
        return Domain("status", "not in", FINISHED_STATUSES)
