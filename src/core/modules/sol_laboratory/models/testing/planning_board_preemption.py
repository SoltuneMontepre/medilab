from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_PLANNING_BOARD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardPreemptionBase
else:
    PlanningBoardPreemptionBase = object


# Bảng Lập Kế Hoạch: the Lab Head preempts a booking that has not started from its details on the board.
class PlanningBoardPreemption(models.AbstractModel, PlanningBoardPreemptionBase):
    _inherit = MODEL_PLANNING_BOARD

    @api.model
    def get_planning_data(self, department_id=False, start=False, days=1):
        data = super().get_planning_data(department_id, start, days)
        if data.get("allowed"):
            data["can_preempt"] = self.env[MODEL_MACHINE_BOOKING]._preempts()
        return data
