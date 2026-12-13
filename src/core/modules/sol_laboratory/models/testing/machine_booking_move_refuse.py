from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_MACHINE_BOOKING_MOVE_REFUSE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking_move_refuse as MachineBookingMoveRefuseBase
else:
    MachineBookingMoveRefuseBase = object


# Từ Chối Yêu Cầu Dời Lịch
class MachineBookingMoveRefuse(models.TransientModel, MachineBookingMoveRefuseBase):
    _name = MODEL_MACHINE_BOOKING_MOVE_REFUSE
    _description = "Refuse a Booking Move"

    if not TYPE_CHECKING:
        # The booking whose move the Lab Head refuses.
        booking_id = fields.Many2one(MODEL_MACHINE_BOOKING, required=True, ondelete="cascade")
        # Why the move is refused; the tester receives it.
        reason = fields.Text(required=True)

    def action_refuse(self):
        self.ensure_one()
        self.booking_id._refuse_move(self.reason)
        return {"type": "ir.actions.act_window_close"}
