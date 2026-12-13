from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.approvals import STATE_REJECTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_SAMPLE_TEST_AT_RISK
from odoo.addons.sol_laboratory.models.testing.machine_booking import OPEN_STATUSES as OPEN_BOOKING_STATUSES
from odoo.addons.sol_laboratory.models.testing.sample_test import OPEN_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestPriorityBase
else:
    SampleTestPriorityBase = object

PRIORITY_RANKS = {"urgent": 0, "due_soon": 1, "normal": 2}
# A sample test the plan places has not started.
PLANNED_TEST_STATUSES = ("waiting", "assigned")
# Fields that change where the plan places a test.
PLAN_FIELDS = frozenset({"due_date", "due_date_reason", "marked_urgent"})


# Chỉ Tiêu Của Mẫu: its priority class in the department's plan and its risk of missing the internal due date.
class SampleTestPriority(models.Model, SampleTestPriorityBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # True when its tester or head of department marked the test urgent, so the plan places it in the urgent class
        # whatever its due date.
        marked_urgent = fields.Boolean(readonly=True, copy=False)
        # Why the test was marked urgent.
        urgent_reason = fields.Text(readonly=True, copy=False)
        # Tester or head of department who marked the test urgent.
        marked_urgent_by_id = fields.Many2one(
            MODEL_PERSON, string="Marked Urgent By", readonly=True, copy=False, ondelete="restrict"
        )
        # True when the test's planned finish is after its internal due date or no free slot lets it finish by then;
        # its tester and head of department are told when it turns true.
        at_risk = fields.Boolean(string="At Risk", readonly=True, copy=False, index=True)
        # True when the plan finds no slot by the due date for the assignee of the testing task while another authorized
        # person of the department has one, so the head assigns another tester or plans OverTime instead of outsourcing.
        tester_not_free = fields.Boolean(string="Tester Not Free", readonly=True, copy=False, index=True)
        # The plan's priority class: urgent when marked urgent or its request is an accepted priority order, due soon when the due date is within the urgency
        # threshold, otherwise normal.
        priority = fields.Selection(
            [("urgent", "Urgent"), ("due_soon", "Due Soon"), ("normal", "Normal")], compute="_compute_priority"
        )
        # True when the current user is the Lab Head, the test's tester or heads the department testing it, while it is
        # open.
        can_mark_urgent = fields.Boolean(compute="_compute_can_mark_urgent")

    def write(self, vals):
        result = super().write(vals)
        if PLAN_FIELDS & set(vals):
            self.env[MODEL_MACHINE_BOOKING]._plan(self.sudo().booking_ids.department_id)
        return result

    @api.depends("marked_urgent", "due_date", "sample_id.request_id.priority")
    def _compute_priority(self):
        hours = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("urgency_hours")
        until = fields.Datetime.now() + timedelta(hours=hours)
        for test in self:
            if test.marked_urgent or test.sudo().sample_id.request_id.priority:
                test.priority = "urgent"
            elif test.due_date and test.due_date <= until:
                test.priority = "due_soon"
            else:
                test.priority = "normal"

    def _awaits_plan(self):
        """Whether the department's plan places the test: it has not started, or its latest result was rejected by the
        head of department or interrupted and assessed as needing a retest, which takes a new booking. A rejected
        correction is redone by a change request, not retested."""
        self.ensure_one()
        test = self.sudo()
        if test.status in PLANNED_TEST_STATUSES:
            return True
        latest = test.result_ids.sorted("id")[-1:]
        retested = (latest.status == STATE_REJECTED and not latest.replaces_id) or (
            latest.is_interrupted and latest.interruption_assessment == "retest"
        )
        return test.status in OPEN_STATUSES and retested

    def _plan_key(self, department):
        """Where the test goes in the department's plan: by priority class, then the earlier expected return date,
        then the earlier arrival in the department."""
        self.ensure_one()
        return self._plan_keys(department)[self.id]

    def _plan_keys(self, department):
        """The plan key of each test, by id, reading the department's handovers of their samples at once."""
        tests = self.sudo()
        handovers = (
            self.env[MODEL_SAMPLE_HANDOVER]
            .sudo()
            .search_fetch(
                Domain("sample_id", "in", tests.sample_id.ids) & Domain("department_id", "=", department.id),
                ["sample_id", "received_at"],
                order="id",
            )
        )
        arrivals = {}
        for handover in handovers:
            arrivals.setdefault(handover.sample_id.id, handover.received_at)
        return {
            test.id: (
                PRIORITY_RANKS[test.priority or "normal"],
                test.sample_id.request_id.committed_date or date.max,
                arrivals.get(test.sample_id.id) or datetime.max,
                test.id,
            )
            for test in tests
        }

    @api.depends_context("uid")
    @api.depends("status")
    def _compute_can_mark_urgent(self):
        person = self.env[MODEL_PERSON]._current()
        for test in self:
            test.can_mark_urgent = bool(person) and test.status in OPEN_STATUSES and test._marks_urgent(person)

    def _marks_urgent(self, person):
        """True when the person is the Lab Head, the assignee of the test's testing task or heads the department testing
        it."""
        self.ensure_one()
        test = self.sudo()
        return (
            self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
            or person == test._testing_task().assignee_id
            or self.env.user in test._testing_department().manager_id.user_id
        )

    def _mark_urgent(self, reason):
        """The Lab Head, the tester or the head of department marks the test urgent, with a reason."""
        self.ensure_one()
        self._check_can_mark_urgent()
        if not (reason or "").strip():
            raise UserError(self.env._("Give a reason for marking the test urgent."))
        person = self.env[MODEL_PERSON]._current()
        self.sudo().write({"marked_urgent": True, "urgent_reason": reason, "marked_urgent_by_id": person.id})

    def action_unmark_urgent(self):
        self._check_can_mark_urgent()
        self.sudo().write({"marked_urgent": False, "urgent_reason": False, "marked_urgent_by_id": False})

    def _check_can_mark_urgent(self):
        for test in self:
            if not test.can_mark_urgent:
                raise UserError(
                    self.env._(
                        "Only the Lab Head, the tester of %s or the head of the department testing it marks it "
                        "urgent, while it is open.",
                        test.display_name,
                    )
                )

    def _is_at_risk(self):
        """True when the test's open booking finishes after its internal due date, or the plan found no slot that lets
        it finish by then."""
        self.ensure_one()
        test = self.sudo()
        if test.status not in OPEN_STATUSES:
            return False
        bookings = test.booking_ids.filtered(lambda booking: booking.status in OPEN_BOOKING_STATUSES)
        due_date = test.due_date
        for booking in bookings:
            finish = booking._planned_finish()
            if finish is None or (due_date and finish > due_date):
                return True
        return False

    def _refresh_risk(self):
        """Work out again which tests are at risk; tell the tester and head of those that just became so."""
        tests = self.sudo()
        risky = tests.filtered(lambda test: test._is_at_risk())
        (tests - risky).filtered("at_risk").at_risk = False
        risky._flag_at_risk()

    def _flag_at_risk(self):
        """Flag the tests at risk of missing their internal due date, and tell the tester and head of department of
        each test that was not at risk yet."""
        new = self.sudo().filtered(lambda test: not test.at_risk)
        new.at_risk = True
        for test in new:
            # Once for each due date: a risk that clears and comes back for the same date tells nobody again.
            due = fields.Datetime.to_string(test.due_date) if test.due_date else "none"
            partners = test._risk_partners() - self.env.user.partner_id
            if not partners:
                continue
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_SAMPLE_TEST_AT_RISK,
                test,
                f"sample_test:{test.id}:at_risk:{due}",
                lambda env, test=test: env._(
                    "%s is at risk of missing its internal due date.", test.with_env(env).display_name
                ),
                subject=test.sample_id.code,
                partners=partners,
            )

    def _risk_partners(self):
        """The contacts told of the tests' risk: the tester of each and the head of the department testing it."""
        partners = self.env["res.partner"]
        for test in self.sudo():
            partners |= test._testing_task().assignee_id.user_id.partner_id
            partners |= test._testing_department().manager_id.user_id.partner_id
        return partners
