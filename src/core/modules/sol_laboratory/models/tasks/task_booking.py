from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskBookingBase
else:
    TaskBookingBase = object


# Công Việc: the head books the machine slot of a testing task from the queue, and its tester proposes one.
class TaskBooking(models.Model, TaskBookingBase):
    _inherit = MODEL_TASK

    if not TYPE_CHECKING:
        # True when the user books the task's proposed booking for a tester, as the head of its department or the Lab Head.
        can_book_machine = fields.Boolean(compute="_compute_booking_rights")
        # True when the user is the task's tester and proposes the slot of its proposed booking for approval.
        can_propose_booking = fields.Boolean(compute="_compute_booking_rights")
        # True when the task's tester proposed a slot that the user approves, so it waits in their department queue.
        proposal_to_approve = fields.Boolean(compute="_compute_booking_rights", search="_search_proposal_to_approve")
        # True when the task's tester books a machine for the draft result they entered for the task's sample test.
        can_book_result_machine = fields.Boolean(compute="_compute_can_book_result_machine")
        # The sample test of a testing task; empty for any other task.
        testing_test_id = fields.Many2one(MODEL_SAMPLE_TEST, compute="_compute_testing_test_id")
        # What the tester did in each step of the testing task's sample test.
        step_log_ids = fields.One2many(related="testing_test_id.step_log_ids")
        # How many steps of the testing task's sample test are ticked.
        step_progress = fields.Char(related="testing_test_id.step_progress")
        # Machine of the task's earliest reserved booking, the one its planned start comes from; empty when it has none.
        booked_machine_id = fields.Many2one(
            MODEL_MACHINE, compute="_compute_booked_machine", compute_sudo=True, string="Machine"
        )

    @api.depends("booking_ids.status", "booking_ids.starts_at", "booking_ids.machine_id")
    def _compute_booked_machine(self):
        for task in self:
            reserved = task.booking_ids.filtered(
                lambda booking: booking.status not in ("proposed", "cancelled") and bool(booking.starts_at)
            )
            task.booked_machine_id = reserved.sorted("starts_at")[:1].machine_id

    @api.depends_context("uid")
    def _compute_booking_rights(self):
        for task in self:
            booking = task._proposed_booking()
            task.can_book_machine, task.can_propose_booking = (
                booking._booking_rights()[0] if booking else (False, False)
            )
            task.proposal_to_approve = task.can_book_machine and booking.sudo().is_pinned

    @api.depends_context("uid")
    @api.depends("document_model", "document_id", "status")
    def _compute_can_book_result_machine(self):
        for task in self:
            test = task._testing_sample_test()
            # A person of the department reads its queue without reading its tests, and books no machine for them.
            task.can_book_result_machine = bool(test) and test.has_access("read") and test.can_book_result_machine

    @api.depends("document_model", "document_id")
    def _compute_testing_test_id(self):
        for task in self:
            task.testing_test_id = task._testing_sample_test()

    def _testing_sample_test(self):
        """The sample test of a testing task; empty for any other task."""
        self.ensure_one()
        if not self.filtered_domain(self._testing_domain()):
            return self.env[MODEL_SAMPLE_TEST]
        return self.env[MODEL_SAMPLE_TEST].browse(self.document_id).exists()

    def _search_proposal_to_approve(self, operator, value):
        if operator != "in" or True not in value:
            return NotImplemented
        bookings = self.env[MODEL_MACHINE_BOOKING]
        return Domain(
            "booking_ids",
            "any",
            Domain("status", "=", "proposed")
            & Domain("is_pinned", "=", True)
            & Domain("person_id", "!=", False)
            & bookings._permission_domain("edit"),
        )

    def _proposed_booking(self):
        """The booking the department's plan proposes for the testing task; empty when it has none."""
        self.ensure_one()
        bookings = self.sudo().booking_ids.filtered(lambda booking: booking.status == "proposed")[:1]
        return self.env[MODEL_MACHINE_BOOKING].browse(bookings.ids)

    def action_start(self):
        """Starting a testing task starts its scheduled bookings, and with them its sample test, sample and request."""
        started = super().action_start()
        for task in self:
            task._testing_sample_test()._sync_step_log()
        self._own_tasks().booking_ids.filtered(lambda booking: booking.status == "scheduled").action_start()
        return started

    def action_book_machine(self):
        self.ensure_one()
        booking = self._proposed_booking()
        if not booking and self.can_book_result_machine:
            return self._testing_sample_test().action_book_result_machine()
        if not booking:
            raise UserError(self.env._("%s has no proposed booking: its sample is not received yet.", self.name))
        return booking.action_book()
