from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.fields import Domain

from odoo.addons.sol_commerce.constants.models import MODEL_PRIORITY_REVIEW
from odoo.addons.sol_commerce.constants.priority import REVIEW_PENDING
from odoo.addons.sol_laboratory.constants.models import MODEL_OPERATIONS_BOARD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_operations_board as OperationsBoardCommerceBase
else:
    OperationsBoardCommerceBase = object

SCOPE_DEPARTMENT = "department"


def _stamp(value):
    return fields.Datetime.to_string(value) if value else False


# Bảng Điều Hành: adds pending priority-order scheduling proposals to the Lab Head's Operations Board.
class OperationsBoardCommerce(models.AbstractModel, OperationsBoardCommerceBase):
    _inherit = MODEL_OPERATIONS_BOARD

    def _proposal_rows(self, scope):
        rows = super()._proposal_rows(scope)
        domain = Domain("status", "=", REVIEW_PENDING)
        if scope == SCOPE_DEPARTMENT:
            domain &= Domain("move_ids.department_id", "=", self._board_department().id)
        reviews = self.env[MODEL_PRIORITY_REVIEW].sudo().search(domain, order="requested_date asc, id desc", limit=20)
        priority_rows = []
        for review in reviews:
            moves = review.move_ids
            departments = sorted({move.department_id.name for move in moves if move.department_id.name})
            machines = sorted(
                {
                    name
                    for move in moves
                    for name in (move.machine_id.name, move.previous_machine_id.name)
                    if name
                }
            )
            affected_orders = sorted(
                {
                    move.sample_test_id.sample_id.request_id.code or move.sample_test_id.sample_id.code
                    for move in moves
                    if move.kind != "incoming" and move.sample_test_id
                }
            )
            mine = self.env[MODEL_PRIORITY_REVIEW].browse(review.ids)
            priority_rows.append(
                {
                    "id": review.id,
                    "model": MODEL_PRIORITY_REVIEW,
                    "kind": "priority_review",
                    "title": review.order_name or "",
                    "reason": review.decision_note or "",
                    "requested_by": review.requested_by_id.name or "",
                    "requested_date": fields.Date.to_string(review.requested_date) if review.requested_date else False,
                    "earliest_date": fields.Date.to_string(review.earliest_date) if review.earliest_date else False,
                    "impact": review.impact or "shifted",
                    "departments": departments,
                    "affected_machines": machines,
                    "affected_orders": affected_orders,
                    "moved_count": review.shifted_count + review.at_risk_count + review.commitment_count,
                    "at_risk_count": review.at_risk_count,
                    "conflict_count": 0,
                    "commitment_count": review.commitment_count,
                    "can_decide": bool(mine.can_decide),
                    "moves": [
                        {
                            "label": move.label or "",
                            "department": move.department_id.name or "",
                            "before_machine": move.previous_machine_id.name or "",
                            "before_start": _stamp(move.previous_starts_at),
                            "after_machine": move.machine_id.name or "",
                            "after_start": _stamp(move.starts_at),
                            "status": move.kind,
                        }
                        for move in moves[:6]
                    ],
                }
            )
        return priority_rows + rows
