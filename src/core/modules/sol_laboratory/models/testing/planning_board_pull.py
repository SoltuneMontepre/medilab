from typing import TYPE_CHECKING, Literal

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_METHOD,
    MODEL_PLANNING_BOARD,
)
from odoo.addons.sol_laboratory.models.testing.planning_board import _stamp

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardPullBase

    from odoo.orm.identifiers import IdType
else:
    PlanningBoardPullBase = object


# Bảng Lập Kế Hoạch: the Lab Head drags a scheduled booking or a whole run into earlier free time.
class PlanningBoardPull(models.AbstractModel, PlanningBoardPullBase):
    _inherit = MODEL_PLANNING_BOARD

    @api.model
    def get_planning_data(
        self, department_id: "IdType | Literal[False]" = False, start: str | Literal[False] = False, days: int = 1
    ):
        """Also whether the user moves scheduled runs, and for each booking when it finished and how long its method
        takes on each machine linked to it, which the board previews while a run is dragged."""
        data = super().get_planning_data(department_id=department_id, start=start, days=days)
        if not data["allowed"]:
            return data
        rows = data["bookings"]
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo().browse([row["id"] for row in rows])
        links = self.env[MODEL_MACHINE_METHOD].sudo().search([("method_id", "in", bookings.method_id.ids)])
        minutes = {}
        for link in links:
            minutes.setdefault(link.method_id.id, {})[str(link.machine_id.id)] = link.duration_minutes
        for row, booking in zip(rows, bookings, strict=True):
            row["finished"] = _stamp(booking.finished_at)
            row["minutes_by_machine"] = minutes.get(row["method_id"], {})
        data["is_lab_head"] = self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        return data
