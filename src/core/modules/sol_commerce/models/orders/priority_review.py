from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_commerce.constants.models import (
    MODEL_PRIORITY_REVIEW,
    MODEL_PRIORITY_REVIEW_MOVE,
    MODEL_SALE_ORDER,
)
from odoo.addons.sol_commerce.constants.priority import (
    IMPACT_SELECTION,
    REVIEW_ACTION,
    REVIEW_APPROVED,
    REVIEW_CANCELLED,
    REVIEW_PENDING,
    REVIEW_REFUSED,
    REVIEW_SELECTION,
    REVIEW_TRIGGER,
)
from odoo.addons.sol_laboratory.constants.feasibility import IMPACT_INFEASIBLE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_PERMISSION_MIXIN,
    MODEL_TASK,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_priority_review as PriorityReviewBase
else:
    PriorityReviewBase = object


# Xét Duyệt Đơn Ưu Tiên
class PriorityReview(models.Model, PriorityReviewBase):
    _name = MODEL_PRIORITY_REVIEW
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _audit_children = ("move_ids",)
    _description = "Priority Review"
    _order = "id desc"
    _rec_name = "order_name"
    # Sales asks for a review; the Head of Laboratory only approves or refuses it.
    _permission_actions = ("read", "edit")

    if not TYPE_CHECKING:
        # The order whose priority request is reviewed.
        order_id = fields.Many2one(MODEL_SALE_ORDER, required=True, ondelete="cascade", index=True, readonly=True)
        # The order's number, which the Head of Laboratory reads without reading the order.
        order_name = fields.Char(string="Order Number", related="order_id.name", store=True)
        # The salesperson who asked for the review.
        requested_by_id = fields.Many2one("res.users", string="Requested by", readonly=True, ondelete="set null")
        # The date the customer asked for the results.
        requested_date = fields.Date(readonly=True)
        # The earliest date the laboratory can return the results; for a request that cannot be met, the date the review's
        # changes reach instead.
        earliest_date = fields.Date(string="Earliest Date", readonly=True)
        # What accepting the request does to the laboratory's work.
        impact = fields.Selection(IMPACT_SELECTION, required=True, readonly=True)
        # Waiting for the Head of Laboratory, approved, refused, or cancelled when Sales changed or declined the order.
        status = fields.Selection(REVIEW_SELECTION, required=True, default=REVIEW_PENDING, readonly=True, index=True)
        # The order's tests and the other tests the simulation places differently.
        move_ids = fields.One2many(MODEL_PRIORITY_REVIEW_MOVE, "review_id", string="Changes", readonly=True)
        # The departments whose work the review places or moves.
        department_ids = fields.Many2many(MODEL_DEPARTMENT, string="Departments", compute="_compute_counts")
        # How many of the order's tests the simulation places.
        incoming_count = fields.Integer(string="New Tests", compute="_compute_counts")
        # How many other tests move and still finish by their internal due date.
        shifted_count = fields.Integer(string="Moved in Time", compute="_compute_counts")
        # How many other tests move past their internal due date.
        at_risk_count = fields.Integer(string="Moved Late", compute="_compute_counts")
        # How many scheduled bookings move.
        commitment_count = fields.Integer(string="Scheduled Moved", compute="_compute_counts")
        # What the Head of Laboratory tells Sales with the decision; required to refuse.
        decision_note = fields.Text(string="Note to Sales")
        # The Head of Laboratory who decided.
        decided_by_id = fields.Many2one("res.users", string="Decided by", readonly=True, ondelete="set null")
        # When it was decided.
        decided_at = fields.Datetime(string="Decided on", readonly=True)
        # True while the review waits and the user may decide it, so the form shows the buttons.
        can_decide = fields.Boolean(compute="_compute_can_decide")

    @api.depends("move_ids.kind", "move_ids.department_id")
    def _compute_counts(self):
        for review in self:
            kinds = review.move_ids.mapped("kind")
            review.department_ids = review.move_ids.department_id
            review.incoming_count = kinds.count("incoming")
            review.shifted_count = kinds.count("shifted")
            review.at_risk_count = kinds.count("at_risk")
            review.commitment_count = kinds.count("commitment")

    @api.depends_context("uid")
    @api.depends("status")
    def _compute_can_decide(self):
        allowed = self._has_permission("edit")
        for review in self:
            review.can_decide = allowed and review.status == REVIEW_PENDING

    @api.model
    def _move_values(self, rows):
        """The values of a review's rows from the rows of the laboratory's simulation."""
        values = []
        for row in rows:
            previous_machine, previous_start, previous_end = row["before"] or (None, False, False)
            machine, start, end = row["after"] or (None, False, False)
            values.append(
                {
                    "kind": row["kind"],
                    "label": row["label"],
                    "department_id": row["department"].id,
                    "sample_test_id": row["test"].id if row["test"] and row["test"].id else False,
                    "booking_id": row["booking"].id if row["booking"] else False,
                    "previous_machine_id": previous_machine.id if previous_machine else False,
                    "previous_starts_at": previous_start,
                    "previous_ends_at": previous_end,
                    "machine_id": machine.id if machine else False,
                    "starts_at": start,
                    "ends_at": end,
                    "due_date": row["due"],
                }
            )
        return values

    def _refresh(self, result):
        """Replace the review's impact and rows with a new result of the laboratory's simulation."""
        self.ensure_one()
        self.move_ids.unlink()
        self.write(
            {
                "impact": result["impact"],
                "earliest_date": result["date"],
                "move_ids": [fields.Command.create(values) for values in self._move_values(result["rows"])],
            }
        )

    def _check_pending(self):
        self.check_access("write")
        if any(review.status != REVIEW_PENDING for review in self):
            raise UserError(self.env._("Only a review that is waiting can be approved or refused."))

    def action_approve(self):
        """Approve the changes the order makes. The simulation runs again first: when the schedule changed meanwhile,
        the review shows the new changes for the Head of Laboratory to check instead."""
        self._check_pending()
        changed = self.browse()
        for review in self:
            order = review.order_id.sudo()
            result = order._priority_assessment()
            if order._priority_signature() != order.priority_signature or self._changes_differ(review, result):
                review.sudo()._refresh(result)
                order._store_priority_assessment(result)
                changed |= review
                continue
            review.sudo().write(
                {"status": REVIEW_APPROVED, "decided_by_id": self.env.uid, "decided_at": fields.Datetime.now()}
            )
            order._priority_review_decided(review)
        self.env[MODEL_TASK]._close_for_document(self - changed, REVIEW_ACTION)
        if changed:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "sticky": True,
                    "message": self.env._(
                        "The schedule changed since the review was asked for. Check the new changes."
                    ),
                    "next": {"type": "ir.actions.client", "tag": "soft_reload"},
                },
            }
        return True

    @api.model
    def _changes_differ(self, review, result):
        """True when a new result moves other work differently than the review shows, or reaches another date for a
        request that cannot be met."""
        shown = {
            (move.kind, move.label, move.machine_id.id, move.starts_at)
            for move in review.move_ids
            if move.kind != "incoming"
        }
        found = {
            (
                row["kind"],
                row["label"],
                row["after"][0].id if row["after"] else False,
                row["after"][1] if row["after"] else False,
            )
            for row in result["rows"]
            if row["kind"] != "incoming"
        }
        moved_date = result["impact"] == IMPACT_INFEASIBLE and review.earliest_date != (result["date"] or False)
        return review.impact != result["impact"] or shown != found or moved_date

    def action_refuse(self):
        """Refuse the changes the order makes, with a note telling Sales why."""
        self._check_pending()
        for review in self:
            if not (review.decision_note or "").strip():
                raise UserError(self.env._("Write a note to Sales saying why the date is refused."))
            review.sudo().write(
                {"status": REVIEW_REFUSED, "decided_by_id": self.env.uid, "decided_at": fields.Datetime.now()}
            )
            review.order_id.sudo()._priority_review_decided(review)
        self.env[MODEL_TASK]._close_for_document(self, REVIEW_ACTION)
        return True

    def _cancel(self):
        """Cancel the waiting reviews, as when Sales changes the order or declines its priority request."""
        waiting = self.sudo().filtered(lambda review: review.status == REVIEW_PENDING)
        waiting.write({"status": REVIEW_CANCELLED})
        self.env[MODEL_TASK]._cancel_for_document(waiting, REVIEW_ACTION)

    def _create_task(self):
        for review in self:
            self.env[MODEL_TASK]._create_for_event(REVIEW_TRIGGER, review)
