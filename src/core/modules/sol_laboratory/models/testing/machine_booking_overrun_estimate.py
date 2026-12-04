from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE
from odoo.addons.sol_laboratory.models.testing.machine_booking import _round_up

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_overrun_estimate as MachineBookingOverrunEstimateBase
else:
    MachineBookingOverrunEstimateBase = object


# Ước Tính Thời Gian Đo Kéo Dài: the tester reports when a measurement past its end ends, or the head sets it.
class MachineBookingOverrunEstimate(models.TransientModel, MachineBookingOverrunEstimateBase):
    _name = MODEL_MACHINE_BOOKING_OVERRUN_ESTIMATE
    _description = "Estimate a Measurement Overrun"

    if not TYPE_CHECKING:
        # The measurement past its end.
        booking_id = fields.Many2one(MODEL_MACHINE_BOOKING, required=True, ondelete="cascade")
        # True when the user reviews the overrun as the head, so the estimate is approved at once.
        can_review = fields.Boolean(compute="_compute_can_review")
        # True when the end cannot be estimated yet.
        cannot_estimate = fields.Boolean()
        # When the measurement is expected to end.
        estimated_end = fields.Datetime()
        # Why the measurement runs on, or what the head found.
        note = fields.Text()

    @api.depends("booking_id")
    @api.depends_context("uid")
    def _compute_can_review(self):
        for wizard in self:
            wizard.can_review = wizard.booking_id.can_review_overrun

    def action_pick(self):
        """Fill the estimated end with a quick pick: the minutes in the context from now, on a slot boundary."""
        self.ensure_one()
        minutes = int(self.env.context.get("pick_minutes") or 0)
        self.estimated_end = _round_up(fields.Datetime.now() + timedelta(minutes=minutes))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Set Estimate") if self.can_review else self.env._("Report Overrun"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_cannot_estimate(self):
        """Report, or as the head decide, that no one can tell yet when the measurement ends."""
        self.cannot_estimate = True
        return self.action_confirm()

    def action_confirm(self):
        self.ensure_one()
        if not self.cannot_estimate and not self.estimated_end:
            raise UserError(self.env._("Give the estimated end, or say that it cannot be estimated."))
        self.booking_id._report_overrun(False if self.cannot_estimate else self.estimated_end, self.note)
        return {"type": "ir.actions.act_window_close"}
