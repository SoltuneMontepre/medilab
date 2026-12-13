from typing import TYPE_CHECKING

from odoo import api, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE, MODEL_MACHINE_BOOKING, MODEL_PARAMETER_METHOD
from odoo.addons.sol_laboratory.constants.scheduling import REPLAN_DEFERRED_CONTEXT, REPLAN_DEFERRED_TOKEN
from odoo.addons.sol_laboratory.models.testing.machine_booking import OPEN_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingReplanBase
else:
    MachineBookingReplanBase = object


# Lịch Đặt Máy: a machine that is added, changed or serviced, or a change of how it runs a testing method, recalculates
# the plans of the departments that use it.
class MachineBookingReplan(models.Model, MachineBookingReplanBase):
    _inherit = MODEL_MACHINE_BOOKING

    @api.model
    def _replan_for_methods(self, methods, machines=None):
        """Return the scheduled bookings the machines can no longer take to the plan, then recalculate the plan of every
        department with an in-house way of testing by one of the methods, or with an open booking on the machines or
        methods, so its waiting and urgent tests take the new capacity and its risk flags and revisions follow."""
        if self.env.context.get(REPLAN_DEFERRED_CONTEXT) is REPLAN_DEFERRED_TOKEN:
            return
        machines = (machines or self.env[MODEL_MACHINE]).sudo().exists()
        methods = methods.sudo().exists()
        if machines:
            machines.flush_recordset(["next_calibration_date", "next_maintenance_date"])
            self._requeue(machines)
        departments = (
            self.env[MODEL_PARAMETER_METHOD]
            .sudo()
            .search([("method_id", "in", methods.ids), ("department_id", "!=", False)])
            .department_id
        )
        departments |= (
            self.sudo()
            .search(
                Domain("status", "in", OPEN_STATUSES)
                & (Domain("machine_id", "in", machines.ids) | Domain("method_id", "in", methods.ids))
            )
            .department_id
        )
        self._plan(departments)
