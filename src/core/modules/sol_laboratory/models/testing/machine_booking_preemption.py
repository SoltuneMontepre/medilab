from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PREEMPT,
    MODEL_MACHINE_METHOD,
    MODEL_MAIL_MESSAGE,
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


class _KeepLaterSlot(Exception):
    """Rolls back returning a priority test's later bookings to the plan when the plan books it no sooner."""


def _check_ends_sooner(test, ends):
    """Raise _KeepLaterSlot unless the plan now books the test to end before `ends`."""
    booked = [item.ends_at for item in test.booking_ids if item.status == "scheduled" and item.ends_at]
    if not booked or min(booked) >= ends:
        raise _KeepLaterSlot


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
        lab_head = self._is_lab_head()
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
    def _check_preempts(self):
        if not self._is_lab_head():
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
        machine linked to the method of a way the test can be tested by, or for the test's tester, or before it has
        one, for a person of its department authorized for its parameter."""
        test = test.sudo()
        ways = self._slot_ways(test, None)
        machines = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "in", ways.method_id.ids)]).machine_id
        people = test.tester_id or self._authorized_people(test._testing_department(), test).get(
            test.parameter_id.id, self.env[MODEL_PERSON]
        )
        bookings = self.sudo().search(
            Domain("status", "=", "scheduled")
            & Domain("sample_test_id", "!=", test.id)
            & (Domain("machine_id", "in", machines.ids) | Domain("person_id", "in", people.ids))
        )
        rank = _rank(test)
        return bookings.filtered(lambda booking: _rank(booking.sample_test_id) > rank)

    @api.model
    def _plan_into_freed_slot(self, test, freed, departments):
        """Return the test's scheduled bookings that start after the freed slot to the plan and recalculate it, so the
        test takes the freed slot first. Kept only when the plan books the test again to end sooner than before;
        otherwise nothing changes, so a later slot the Lab Head approved is not lost. True when kept."""
        later = test.booking_ids.filtered(
            lambda item: item.status == "scheduled" and item.starts_at and freed and item.starts_at > freed
        )
        if not later:
            return False
        ends = min(item.ends_at for item in later if item.ends_at)
        try:
            with self.env.cr.savepoint():
                later._set({"status": "proposed", "starts_at": False, "ends_at": False})
                self._plan(departments)
                _check_ends_sooner(test, ends)
        except _KeepLaterSlot:
            self.env.invalidate_all()
            return False
        return True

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
        if not (priority_test and self._plan_into_freed_slot(priority_test, start, departments)):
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
