from typing import TYPE_CHECKING, Literal

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_PLANNING_BOARD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardPreemptionBase

    from odoo.orm.identifiers import IdType
else:
    PlanningBoardPreemptionBase = object


# Bảng Lập Kế Hoạch: the Lab Head preempts a booking that has not started from its details on the board.
class PlanningBoardPreemption(models.AbstractModel, PlanningBoardPreemptionBase):
    _inherit = MODEL_PLANNING_BOARD

    @api.model
    def get_planning_data(
        self, department_id: "IdType | Literal[False]" = False, start: str | Literal[False] = False, days: int = 1
    ):
        data = super().get_planning_data(department_id, start, days)
        if data.get("allowed"):
            data["can_preempt"] = self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        return data
