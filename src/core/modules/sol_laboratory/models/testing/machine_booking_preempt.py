from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_PREEMPT,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking_preemption import _rank
from odoo.addons.sol_laboratory.models.testing.sample_test import OPEN_STATUSES
from odoo.addons.sol_laboratory.models.testing.sample_test_priority import PRIORITY_RANKS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_preempt as MachineBookingPreemptBase
else:
    MachineBookingPreemptBase = object


# Nhường Lịch Cho Việc Ưu Tiên: the Lab Head cancels a booking that has not started to give its slot to
# higher-priority work.
class MachineBookingPreempt(models.TransientModel, MachineBookingPreemptBase):
    _name = MODEL_MACHINE_BOOKING_PREEMPT
    _description = "Preempt a Booking"

    if not TYPE_CHECKING:
        # The scheduled booking to cancel.
        booking_id = fields.Many2one(
            MODEL_MACHINE_BOOKING,
            string="Booking",
            required=True,
            ondelete="cascade",
            domain="[('id', 'in', allowed_booking_ids)]",
        )
        # The higher-priority sample test the slot is freed for; optional.
        priority_test_id = fields.Many2one(
            MODEL_SAMPLE_TEST, string="For Test", domain="[('id', 'in', allowed_test_ids)]"
        )
        # Why the booking is preempted, which its tester is told.
        reason = fields.Text(required=True)
        # The bookings that can be preempted: scheduled ones, for the priority test those of a lower priority class on
        # a machine or tester it can use.
        allowed_booking_ids = fields.Many2many(MODEL_MACHINE_BOOKING, compute="_compute_allowed_booking_ids")
        # The open tests of a higher priority class than the booking's test.
        allowed_test_ids = fields.Many2many(MODEL_SAMPLE_TEST, compute="_compute_allowed_test_ids")

    @api.model
    def default_get(self, fields_list):
        self.env[MODEL_MACHINE_BOOKING]._check_preempts()
        return super().default_get(fields_list)

    @api.depends("priority_test_id")
    def _compute_allowed_booking_ids(self):
        bookings = self.env[MODEL_MACHINE_BOOKING]
        for wizard in self:
            # ponytail: without a test every scheduled booking is offered; page them if a laboratory holds thousands.
            wizard.allowed_booking_ids = (
                bookings._preemptable_for(wizard.priority_test_id)
                if wizard.priority_test_id
                else bookings.sudo().search([("status", "=", "scheduled")])
            )

    @api.depends("booking_id")
    def _compute_allowed_test_ids(self):
        hours = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("urgency_hours")
        # Only urgent and due-soon tests outrank another test.
        tests = (
            self.env[MODEL_SAMPLE_TEST]
            .sudo()
            .search(
                Domain("status", "in", OPEN_STATUSES)
                & (
                    Domain("marked_urgent", "=", True)
                    | Domain("sample_id.request_id.priority", "=", True)
                    | Domain("due_date", "<=", fields.Datetime.now() + timedelta(hours=hours))
                )
            )
        )
        for wizard in self:
            rank = _rank(wizard.booking_id.sample_test_id) if wizard.booking_id else PRIORITY_RANKS["normal"]
            wizard.allowed_test_ids = tests.filtered(lambda test, rank=rank: _rank(test) < rank)

    def action_confirm(self):
        self.ensure_one()
        self.booking_id._preempt(self.reason, self.priority_test_id)
        return {"type": "ir.actions.act_window_close"}
