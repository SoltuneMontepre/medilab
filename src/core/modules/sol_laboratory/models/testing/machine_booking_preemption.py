from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PREEMPT,
    MODEL_MACHINE_METHOD,
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_PERSON,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_PREEMPTED
from odoo.addons.sol_laboratory.constants.scheduling import SCHEDULING_CONTEXT, SCHEDULING_TOKEN
from odoo.addons.sol_laboratory.models.testing.sample_test_priority import PRIORITY_RANKS
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingPreemptionBase
else:
    MachineBookingPreemptionBase = object

# Fields only a preemption writes.
PREEMPTION_FIELDS = frozenset({"preempted_by_id", "preempted_at", "preempted_reason", "preempted_for_test_id"})


def _rank(test):
    """The plan's priority class of the test as a number: the lower, the sooner the plan places it."""
    return PRIORITY_RANKS[test.sudo().priority or "normal"]


# Lịch Đặt Máy: the Lab Head cancels a booking that has not started to give its slot to higher-priority work, even when
# its test then misses its date; the booking keeps who preempted it, when, why and for which test.
class MachineBookingPreemption(models.Model, MachineBookingPreemptionBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # The Lab Head who preempted the booking.
        preempted_by_id = fields.Many2one(
            MODEL_PERSON, string="Preempted By", readonly=True, copy=False, ondelete="set null"
        )
        # When the booking was preempted.
        preempted_at = fields.Datetime(string="Preempted At", readonly=True, copy=False, index="btree_not_null")
        # Why the Lab Head preempted the booking.
        preempted_reason = fields.Text(string="Preemption Reason", readonly=True, copy=False)
        # The higher-priority sample test the booking made room for; empty when the Lab Head named none.
        preempted_for_test_id = fields.Many2one(
            MODEL_SAMPLE_TEST, string="Preempted For", readonly=True, copy=False, ondelete="set null"
        )
        # True when the user may preempt the booking: the Lab Head, while it is scheduled.
        can_preempt = fields.Boolean(compute="_compute_can_preempt")

    @api.depends("status")
    @api.depends_context("uid")
    def _compute_can_preempt(self):
        lab_head = self._preempts()
        for booking in self:
            booking.can_preempt = lab_head and booking.status == "scheduled"

    def write(self, vals):
        if (
            PREEMPTION_FIELDS & set(vals)
            and not self.env.su
            and self.env.context.get(SCHEDULING_CONTEXT) is not SCHEDULING_TOKEN
        ):
            raise UserError(self.env._("Only a preemption records who preempted a booking, when, why and for what."))
        return super().write(vals)

    @api.model
    def _preempts(self):
        """True when the user is the Lab Head, who edits the bookings of every department."""
        return self.env.su or "all" in self.env[MODEL_MACHINE_BOOKING]._user_scopes("edit")

    @api.model
    def _check_preempts(self):
        if not self._preempts():
            raise AccessError(self.env._("Only the Lab Head preempts a booking."))

    def action_preempt(self):
        """Open Preempt Booking on the booking."""
        self.ensure_one()
        self._check_preempts()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Preempt Booking"),
            "res_model": MODEL_MACHINE_BOOKING_PREEMPT,
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_booking_id": self.id},
        }

    @api.model
    def _preemptable_for(self, test):
        """The scheduled bookings the Lab Head may preempt for the test: of tests of a lower priority class, on a
        machine linked to the method of a way the test can be tested by, or for a tester authorized for its
        parameter."""
        test = test.sudo()
        ways = test.accepted_method_id or self.env[MODEL_PARAMETER_METHOD].sudo().search(
            [
                ("parameter_id", "=", test.parameter_id.id),
                ("department_id", "!=", False),
                ("applicability_ids.sample_type_id", "=", test.sample_id.sample_type_id.id),
            ]
        )
        machines = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "in", ways.method_id.ids)]).machine_id
        people = (
            self.env[MODEL_PARAMETER_AUTHORIZATION]
            .sudo()
            .search([("parameter_id", "=", test.parameter_id.id)])
            .person_id
        )
        bookings = self.sudo().search(
            Domain("status", "=", "scheduled")
            & Domain("sample_test_id", "!=", test.id)
            & (Domain("machine_id", "in", machines.ids) | Domain("person_id", "in", people.ids))
        )
        rank = _rank(test)
        return bookings.filtered(lambda booking: _rank(booking.sample_test_id) > rank)

    def _preempt(self, reason, priority_test=None):
        """Cancel the scheduled booking to give its slot to higher-priority work, recording who did it, when, why and
        for which test. Its sample test and order stay open: the plans of its department and of the priority test are
        recalculated at once, so waiting urgent work takes the freed slot and the test is placed again or flagged at
        risk, and its tester is told."""
        self.ensure_one()
        self._check_preempts()
        booking = self.sudo()
        priority_test = (priority_test or self.env[MODEL_SAMPLE_TEST]).sudo()
        if booking.status != "scheduled":
            raise UserError(
                self.env._(
                    "Only a scheduled booking that has not started can be preempted, not %s.", booking.display_name
                )
            )
        if not (reason or "").strip():
            raise UserError(self.env._("Give a reason for preempting the booking."))
        if priority_test:
            if _rank(booking.sample_test_id) <= _rank(priority_test):
                raise UserError(
                    self.env._(
                        "%(booking)s is not of a lower priority than %(test)s.",
                        booking=booking.display_name,
                        test=priority_test.display_name,
                    )
                )
            if booking not in self._preemptable_for(priority_test):
                raise UserError(
                    self.env._(
                        "%(booking)s uses no machine or tester %(test)s can use.",
                        booking=booking.display_name,
                        test=priority_test.display_name,
                    )
                )
        start = booking.starts_at
        booking._set(
            {
                "status": "cancelled",
                "preempted_by_id": self.env[MODEL_PERSON]._current().id,
                "preempted_at": fields.Datetime.now(),
                "preempted_reason": reason.strip(),
                "preempted_for_test_id": priority_test.id,
            }
        )
        departments = booking.department_id
        if priority_test:
            departments |= priority_test._testing_department()
            # The priority test's own later bookings go back to the plan, which places it first in the freed slot.
            priority_test.booking_ids.filtered(
                lambda item: item.status == "scheduled" and item.starts_at and start and item.starts_at > start
            )._set({"status": "proposed", "starts_at": False, "ends_at": False})
        self._plan(departments)
        tester = booking.person_id.user_id
        if tester and tester != self.env.user:
            self.env[MODEL_MAIL_MESSAGE].raise_event(
                EVENT_MACHINE_BOOKING_PREEMPTED,
                booking,
                f"machine_booking:{booking.id}:preempted",
                lambda env: env._(
                    "%(booking)s at %(start)s was cancelled to make room for higher-priority work: %(reason)s. The plan "
                    "books the test again.",
                    booking=booking.with_env(env).display_name,
                    start=notice_datetime(env, start),
                    reason=booking.preempted_reason,
                ),
                subject=booking.display_name,
                partners=tester.partner_id,
            )
