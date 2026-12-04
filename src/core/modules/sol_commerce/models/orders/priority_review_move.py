from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_commerce.constants.models import MODEL_PRIORITY_REVIEW, MODEL_PRIORITY_REVIEW_MOVE
from odoo.addons.sol_commerce.constants.priority import MOVE_SELECTION
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE_TEST,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_priority_review_move as PriorityReviewMoveBase
else:
    PriorityReviewMoveBase = object


# Thay Đổi Lịch Của Đơn Ưu Tiên: a test the priority order places or moves, before and after.
class PriorityReviewMove(models.Model, PriorityReviewMoveBase):
    _name = MODEL_PRIORITY_REVIEW_MOVE
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Priority Review Change"
    _order = "review_id desc, kind_rank, starts_at, id"
    _rec_name = "label"
    # The simulation writes the rows; they are decided through their review.
    _permission_actions = ("read",)

    if not TYPE_CHECKING:
        # The review.
        review_id = fields.Many2one(MODEL_PRIORITY_REVIEW, required=True, ondelete="cascade", index=True, readonly=True)
        # New for the order's own test, otherwise what the move does to another test.
        kind = fields.Selection(MOVE_SELECTION, string="Change", required=True, readonly=True)
        # The order of the kinds in a list: the order's tests, then the most serious moves first.
        kind_rank = fields.Integer(compute="_compute_kind_rank", store=True)
        # The test: the order's way of testing, or another test's lab code and parameter.
        label = fields.Char(string="Test", required=True, readonly=True)
        # The department testing it.
        department_id = fields.Many2one(MODEL_DEPARTMENT, ondelete="set null", readonly=True)
        # The other test that moves; empty for the order's own test.
        sample_test_id = fields.Many2one(MODEL_SAMPLE_TEST, ondelete="set null", readonly=True)
        # The booking that moves, proposed or scheduled; empty for a test whose sample has not arrived.
        booking_id = fields.Many2one(MODEL_MACHINE_BOOKING, ondelete="set null", readonly=True)
        # The machine of the slot the test leaves.
        previous_machine_id = fields.Many2one(
            MODEL_MACHINE, string="Previous Machine", ondelete="set null", readonly=True
        )
        # Start of the slot the test leaves.
        previous_starts_at = fields.Datetime(string="Previous Start", readonly=True)
        # End of the slot the test leaves.
        previous_ends_at = fields.Datetime(string="Previous End", readonly=True)
        # The machine of the new slot; empty when the way needs none or no slot is found.
        machine_id = fields.Many2one(MODEL_MACHINE, ondelete="set null", readonly=True)
        # Start of the new slot.
        starts_at = fields.Datetime(string="New Start", readonly=True)
        # End of the new slot.
        ends_at = fields.Datetime(string="New End", readonly=True)
        # The internal due date of the other test.
        due_date = fields.Datetime(string="Internal Due Date", readonly=True)

    @api.depends("kind")
    def _compute_kind_rank(self):
        ranks = {"incoming": 0, "commitment": 1, "at_risk": 2, "shifted": 3}
        for move in self:
            move.kind_rank = ranks.get(move.kind or "", 9)
