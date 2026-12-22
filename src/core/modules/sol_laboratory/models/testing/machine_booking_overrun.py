from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE,
    MODEL_MAIL_MESSAGE,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_MACHINE_BOOKING_OVERRUN
from odoo.addons.sol_laboratory.constants.tasks import OVERRUN_REPORTED_TRIGGER, REVIEW_OVERRUN_ACTION
from odoo.addons.sol_laboratory.models.testing.machine_booking import HELD_INDEFINITELY, HOLDING_OVERRUN_STATES
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingOverrunBase
else:
    MachineBookingOverrunBase = object

OVERRUN_STATES = [
    ("overdue", "Overdue"),
    ("awaiting_review", "Awaiting Review"),
    ("extended", "Extended"),
    ("unknown", "Unknown"),
]


# Lịch Đặt Máy: a measurement past its end gets an estimate of when it ends, which the head reviews, so that the plan and
# the feasibility check hold its machine until then instead of for good.
class MachineBookingOverrun(models.Model, MachineBookingOverrunBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # Overdue once the measurement runs past its end; awaiting review once its tester reports when it ends or that
        # they cannot tell; extended once the head approves an estimate; unknown when the head finds no reliable one.
        overrun_state = fields.Selection(OVERRUN_STATES, string="Overrun", readonly=True, copy=False, index=True)
        # When the measurement is expected to end, as its tester reports it or the head sets it; empty while unknown.
        estimated_end = fields.Datetime(string="Estimated End", readonly=True, copy=False)
        # Why the measurement runs on, or what the head found.
        overrun_note = fields.Text(readonly=True, copy=False)
        # True when the user is the tester of a measurement past its end and may report when it ends.
        can_report_overrun = fields.Boolean(compute="_compute_overrun_rights")
        # True when the user may edit the booking, as its head, and reviews the estimate of a measurement past its end.
        can_review_overrun = fields.Boolean(compute="_compute_overrun_rights")

    @api.depends("status", "ends_at")
    @api.depends_context("uid")
    def _compute_overrun_rights(self):
        for booking, (can_review, is_tester) in zip(self, self._booking_rights(), strict=True):
            overrun = booking._is_overrun()
            booking.can_review_overrun = overrun and can_review
            booking.can_report_overrun = overrun and (is_tester or can_review)

    def write(self, vals):
        # A measurement that ends, by its result, being marked finished or cancelled, has nothing left to review.
        ending = (
            self.filtered(lambda booking: booking.overrun_state == "awaiting_review")
            if vals.get("status", "in_progress") != "in_progress"
            else self.browse()
        )
        result = super().write(vals)
        if ending:
            self.env[MODEL_TASK]._cancel_for_document(ending, REVIEW_OVERRUN_ACTION)
        return result

    def _held_until(self, now):
        """Until when each measurement past its end holds its machine, as its tester or head asked: the end reported or
        approved while it has not passed, for good when they gave none, and not at all once the end they gave passed or
        nobody asked. Returns the latest of them, or None when none holds its machine."""
        untils = [booking._holds_until(now) for booking in self]
        return max((until for until in untils if until), default=None)

    def _holds_until(self, now):
        self.ensure_one()
        if not self._is_overrun() or self.overrun_state not in HOLDING_OVERRUN_STATES:
            return None
        if self.overrun_state == "unknown" or not self.estimated_end:
            return HELD_INDEFINITELY
        return self.estimated_end if self.estimated_end > now else None

    def _mark_overdue(self):
        """A measurement whose end, or approved estimate, passed is overdue until its tester or head says more."""
        now = fields.Datetime.now()
        overdue = self.filtered(
            lambda booking: (
                booking.status == "in_progress"
                and (
                    not booking.overrun_state
                    or (booking.overrun_state == "extended" and (booking.estimated_end or now) <= now)
                )
            )
        )
        if overdue:
            overdue._set({"overrun_state": "overdue", "estimated_end": False})

    def _is_overrun(self):
        """True when the measurement is in progress and its end has passed, whether or not the overrun job saw it."""
        self.ensure_one()
        return self.status == "in_progress" and bool(self.ends_at) and self.ends_at <= fields.Datetime.now()

    def _overrun_warning(self):
        """What happens next for a measurement past its end, or False once the head has approved when it ends."""
        self.ensure_one()
        booking = self.sudo()
        if booking.overrun_state == "extended" and booking.estimated_end:
            return False
        if booking.overrun_state == "awaiting_review":
            if booking.estimated_end:
                return self.env._("Behind schedule. The new end time is waiting for the head of department's approval.")
            return self.env._(
                "Behind schedule. The tester cannot estimate the end yet; waiting for the head of department."
            )
        if booking.overrun_state == "unknown":
            return self.env._("Behind schedule, with no estimated end time.")
        return self.env._(
            "Past its end, so the machine is free again. Report when the measurement will finish to keep the machine."
        )

    def _check_overrun(self):
        for booking in self:
            if not booking._is_overrun():
                raise UserError(self.env._("Only a measurement in progress past its end has an overrun to estimate."))

    def action_report_overrun(self):
        """Open the dialog where the tester reports when the measurement ends, or the head sets it."""
        self.ensure_one()
        self._check_overrun()
        if not (self.can_report_overrun or self.can_review_overrun):
            raise AccessError(self.env._("Only the tester or the head of the booking estimates its overrun."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Set Estimate") if self.can_review_overrun else self.env._("Report Overrun"),
            "res_model": MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE,
            "view_mode": "form",
            "target": "new",
            "context": {"default_booking_id": self.id, "default_estimated_end": self.estimated_end},
        }

    def _report_overrun(self, estimated_end, note):
        """The tester reports when the measurement ends, or no time when they cannot tell; the head reviews it."""
        self.ensure_one()
        self._check_overrun()
        if not self.can_report_overrun:
            raise AccessError(self.env._("Only the tester or the head of the booking estimates its overrun."))
        if self.can_review_overrun:
            self._set_overrun_estimate(estimated_end, note)
            return
        self._check_estimate(estimated_end)
        self._set({"overrun_state": "awaiting_review", "estimated_end": estimated_end or False, "overrun_note": note})
        self._open_review_task()
        self._notify_overrun_reported()

    def _set_overrun_estimate(self, estimated_end, note):
        """The head sets when the measurement ends, which the plan and the feasibility check then hold its machine
        until; no time makes it unknown."""
        self.ensure_one()
        self._check_overrun()
        if not self.can_review_overrun:
            raise AccessError(self.env._("Only the head of the booking reviews its overrun."))
        self._check_estimate(estimated_end)
        state = "extended" if estimated_end else "unknown"
        self._set({"overrun_state": state, "estimated_end": estimated_end or False, "overrun_note": note})
        self.env[MODEL_TASK]._close_for_document(self, REVIEW_OVERRUN_ACTION)
        self._plan(self.sudo().department_id)

    def _check_estimate(self, estimated_end):
        if estimated_end and estimated_end <= fields.Datetime.now():
            raise UserError(self.env._("The estimated end must be later than now."))

    def action_accept_overrun_estimate(self):
        """The head accepts the end the tester estimated."""
        for booking in self:
            if booking.overrun_state != "awaiting_review" or not booking.estimated_end:
                raise UserError(self.env._("Only an estimated end the tester reported can be accepted."))
            booking._set_overrun_estimate(booking.estimated_end, booking.overrun_note)

    def action_mark_overrun_unknown(self):
        """The head finds no reliable estimate: the machine stays held until the measurement is finished, and orders
        that need it are not yet assessable."""
        for booking in self:
            booking._set_overrun_estimate(False, booking.overrun_note)

    def _open_review_task(self):
        """Give the head of each booking's department a task to review what its tester reported, unless one is open."""
        tasks = self.env[MODEL_TASK]
        for booking in self.sudo().filtered(lambda booking: booking.overrun_state == "awaiting_review"):
            department = booking.department_id
            if department and not tasks._system_tasks_of(booking, REVIEW_OVERRUN_ACTION):
                tasks._create_for_event(
                    OVERRUN_REPORTED_TRIGGER, document=booking, department=department, **department._head_assignment()
                )

    @api.model
    def _open_missing_review_tasks(self):
        """Give the heads the tasks of the overruns already waiting for their review without one."""
        self.sudo().search(
            [("overrun_state", "=", "awaiting_review"), ("status", "=", "in_progress")]
        )._open_review_task()

    def _notify_overrun_reported(self):
        """Tell the head of the department what the tester reported, for review."""
        self.ensure_one()
        booking = self.sudo()
        head = booking.department_id.manager_id.user_id
        if not head or head == self.env.user:
            return
        estimate = booking.estimated_end

        def body(env):
            if estimate:
                return env._(
                    "%(booking)s on %(machine)s is expected to end at %(end)s. Review the estimate.",
                    booking=booking.display_name,
                    machine=booking.machine_id.display_name,
                    end=notice_datetime(env, estimate),
                )
            return env._(
                "The tester of %(booking)s on %(machine)s cannot estimate when it ends. Review the overrun.",
                booking=booking.display_name,
                machine=booking.machine_id.display_name,
            )

        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_MACHINE_BOOKING_OVERRUN,
            booking,
            f"machine_booking:{booking.id}:{fields.Datetime.to_string(fields.Datetime.now())}:overrun_reported",
            body,
            subject=booking.display_name,
            partners=head.partner_id,
        )

    @api.model
    def _overrun_held_domain(self, now):
        """The measurements past their end whose approved estimate has not passed: they hold their machine until then."""
        return Domain("overrun_state", "=", "extended") & Domain("estimated_end", ">", now)
