from typing import TYPE_CHECKING, Literal

from odoo import api, fields, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_PLANNING_BOARD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_planning_board as PlanningBoardLateBase

    from odoo.orm.identifiers import IdType
else:
    PlanningBoardLateBase = object


# Bảng Lập Kế Hoạch: the department's late bookings, listed at the start of their machine's row whatever the period.
class PlanningBoardLate(models.AbstractModel, PlanningBoardLateBase):
    _inherit = MODEL_PLANNING_BOARD

    @api.model
    def get_planning_data(
        self, department_id: "IdType | Literal[False]" = False, start: str | Literal[False] = False, days: int = 1
    ):
        """Also the department's bookings that missed their start or run past their end, on any day."""
        data = super().get_planning_data(department_id=department_id, start=start, days=days)
        if not data["allowed"]:
            return data
        now = fields.Datetime.now()
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        overrun = Domain("status", "=", "in_progress") & Domain("ends_at", "<=", now)
        late = bookings.search(
            Domain("department_id", "=", data["department"]["id"])
            & Domain("machine_id", "!=", False)
            & (bookings._missed_domain() | overrun),
            order="starts_at, id",
        )
        data["late"] = [self._booking_row(booking, now, {}) for booking in late]
        return data
