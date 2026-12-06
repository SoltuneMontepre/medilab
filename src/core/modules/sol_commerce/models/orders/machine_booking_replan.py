from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING
from odoo.addons.sol_laboratory.constants.scheduling import REPLAN_DEFERRED_CONTEXT, REPLAN_DEFERRED_TOKEN

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingReplanBase
else:
    MachineBookingReplanBase = object

# The answers of an order the feasibility check works out on every read, and its timeline.
FEASIBILITY_FIELDS = [
    "can_perform",
    "can_perform_reason",
    "in_time",
    "in_time_reason",
    "unmarked_tests",
    "return_timeline",
]


# Lịch Đặt Máy: the answers Sales reads on open orders follow a change of the machines at once.
class MachineBookingReplan(models.Model, MachineBookingReplanBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.model
    def _replan_for_methods(self, methods, machines=None):
        """Also work out again the answers of the draft and sent orders, and the expected return date of the drafts
        whose ways of testing use the methods."""
        result = super()._replan_for_methods(methods, machines)
        if self.env.context.get(REPLAN_DEFERRED_CONTEXT) is REPLAN_DEFERRED_TOKEN:
            return result
        orders = self.env[MODEL_SALE_ORDER].sudo()
        orders.invalidate_model(FEASIBILITY_FIELDS)
        drafts = orders.search([("state", "=", "draft")]).filtered(
            lambda order: bool(order._ways().method_id & methods)
        )
        self.env.add_to_compute(orders._fields["committed_date"], drafts)
        return result
