from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_MACHINE_BOOKING,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_PLAN_REVISION,
    MODEL_PLAN_REVISION_MOVE,
)
from odoo.addons.sol_laboratory.constants.xml_ids import BOOKING_READER_GROUPS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_plan_revision as PlanRevisionBase
else:
    PlanRevisionBase = object


# Phương Án Xếp Lại Lịch
class PlanRevision(models.Model, PlanRevisionBase):
    _name = MODEL_PLAN_REVISION
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _audit_children = ("move_ids",)
    _description = "Plan Revision"
    _order = "id desc"
    _rec_name = "department_id"
    # The scheduler proposes revisions; heads only approve or reject them.
    _permission_actions = ("read",)

    if not TYPE_CHECKING:
        # The department whose plan was recalculated.
        department_id = fields.Many2one(MODEL_DEPARTMENT, required=True, ondelete="restrict", index=True, readonly=True)
        # Why the plan was recalculated: the urgent work it makes room for, or the runs it combines.
        reason = fields.Text(required=True, readonly=True, groups=BOOKING_READER_GROUPS)
        # What the revision is for: urgent work that needs the slots of scheduled bookings, combining runs so that the
        # machines start fewer times, or urgent work a head fits in by pushing back the rest of a machine's day.
        kind = fields.Selection(
            [("urgent", "Urgent Work"), ("combine", "Combined Runs"), ("push_back", "Push Back")],
            required=True,
            default="urgent",
            readonly=True,
            index=True,
        )
        # How many runs the revision empties; zero for urgent work.
        runs_saved = fields.Integer(readonly=True)
        # True when the combination stopped at its limit of moves, so the next calculation goes on from its result.
        continues = fields.Boolean(readonly=True)
        # Proposed until every move to approve is approved, which applies it; rejected by a head; cancelled by a newer
        # recalculation. A proposed revision also keeps the moves held back until Sales records a customer's agreement.
        status = fields.Selection(
            [("proposed", "Proposed"), ("applied", "Applied"), ("rejected", "Rejected"), ("cancelled", "Cancelled")],
            required=True,
            default="proposed",
            readonly=True,
            index=True,
        )
        # The bookings the revision moves, holds back or finds in conflict.
        move_ids = fields.One2many(MODEL_PLAN_REVISION_MOVE, "revision_id", string="Moves", readonly=True)
        # True when the current user heads a department the revision affects and it is still proposed, so the form shows
        # the reject button.
        can_decide = fields.Boolean(compute="_compute_can_decide")
        # True when, besides, a move of their department waits for their approval, so the form shows the approve button.
        can_approve = fields.Boolean(compute="_compute_can_decide")

    @api.depends_context("uid")
    @api.depends("status", "move_ids.department_id", "move_ids.status")
    def _compute_can_decide(self):
        for revision in self:
            mine = (
                revision.move_ids._of_my_departments() if revision.status == "proposed" else revision.move_ids.browse()
            )
            revision.can_decide = bool(mine)
            revision.can_approve = any(move.status == "proposed" for move in mine)

    @api.model
    def _signature(self, moves):
        """What a set of moves proposes, from where to where, to tell a recalculation that changes nothing from one that
        does: an approved move counts as the proposed move it was."""
        return {
            (
                move.booking_id.id,
                move.previous_machine_id.id,
                move.previous_starts_at,
                move.machine_id.id,
                move.starts_at,
                move.ends_at,
                "proposed" if move.status == "approved" else move.status,
            )
            for move in moves
        }

    @api.model
    def _lock_department(self, department):
        """Two recalculations of one department see each other's revisions: writing the department's row makes the later
        one fail on a concurrent update, which retries it on what the first committed."""
        self.env.cr.execute(
            SQL(
                "UPDATE %s SET write_date = write_date WHERE id = %s",
                SQL.identifier(self.env[MODEL_DEPARTMENT]._table),
                department.id,
            )
        )

    @api.model
    def _renew(self, department, rows, reason, kind="urgent", values=None):
        """Make the department's open revision of the kind the one the recalculation gives: keep it when it proposes the
        same, cancel it and propose the new one otherwise, unless a head rejected that very revision. A revision for
        urgent work replaces an open one that combines runs. Each row is (booking, slot, status), a slot being (way,
        machine, start, length) as the scheduler finds it; values are the new revision's other values."""
        revisions = self.sudo()
        open_domain = [("department_id", "=", department.id), ("status", "=", "proposed")]
        current = revisions.search(open_domain + [("kind", "=", kind)])
        moves = [
            {
                "booking_id": booking.id,
                "department_id": department.id,
                "machine_id": machine.id,
                "previous_machine_id": booking.machine_id.id,
                "previous_starts_at": booking.starts_at,
                "previous_ends_at": booking.ends_at,
                "starts_at": start,
                "ends_at": start + length,
                "status": status,
            }
            for booking, (_way, machine, start, length), status in rows
        ]
        wanted = {
            (
                vals["booking_id"],
                vals["previous_machine_id"],
                vals["previous_starts_at"],
                vals["machine_id"],
                vals["starts_at"],
                vals["ends_at"],
                vals["status"],
            )
            for vals in moves
        }
        if (current and wanted == self._signature(current.move_ids)) or not (current or wanted):
            return
        # Only one recalculation of the department changes its revisions at a time, so it keeps one open revision.
        revisions._lock_department(department)
        current.status = "cancelled"
        if not wanted:
            return
        rejected = revisions.search(
            [("department_id", "=", department.id), ("status", "=", "rejected"), ("kind", "=", kind)],
            order="id desc",
            limit=1,
        )
        if rejected and wanted == self._signature(rejected.move_ids):
            return
        if kind == "urgent":
            revisions.search(open_domain + [("kind", "=", "combine")]).status = "cancelled"
        revisions.create(
            {
                "department_id": department.id,
                "reason": reason,
                "kind": kind,
                "move_ids": [(0, 0, vals) for vals in moves],
                **(values or {}),
            }
        )

    def action_approve(self):
        """The head of a department approves the moves of their department. The revision is applied once every move to
        approve is approved, by the head of each department. A revision that combines runs is worked out again
        first, and any revision that fails the checks of applying it is worked out again then; when the result
        changed, the new revision replaces it and nothing is approved or applied."""
        person = self.env[MODEL_PERSON]._current()
        # Heads of two departments may approve the last moves at once; writing the revision makes the later approval
        # fail on a concurrent update and run again, so that it sees the other's approval and applies the revision.
        self._lock()
        replaced = False
        for revision in self:
            if revision.status != "proposed":
                raise UserError(self.env._("Only a proposed plan revision can be approved."))
            decidable = revision.move_ids._of_my_departments()
            if not decidable:
                raise AccessError(self.env._("Only the head of an affected department approves its moves."))
            mine = decidable.filtered(lambda move: move.status == "proposed")
            if not mine:
                raise UserError(self.env._("No move waits for your approval."))
            if revision.kind == "combine" and revision._combination_changed():
                replaced = True
                continue
            mine.sudo().write({"status": "approved", "approved_by_id": person.id})
            replaced = revision._apply_when_approved() or replaced
        if replaced:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "message": self.env._(
                        "The plan changed since the revision was proposed; it was worked out again for approval."
                    ),
                    "next": {"type": "ir.actions.client", "tag": "soft_reload"},
                },
            }
        return True

    def _after_moves(self):
        """What applying the revision does once its bookings moved; nothing for a recalculation's revision."""

    def _combination_changed(self):
        """Work the combination out again; when the result differs, the new revision replaces this one: True then."""
        self.ensure_one()
        bookings = self.env[MODEL_MACHINE_BOOKING].sudo()
        rows, _saved, _continues = bookings._combined_runs(self.department_id)
        wanted = {
            (booking.id, booking.machine_id.id, booking.starts_at, slot[1].id, slot[2], slot[2] + slot[3], status)
            for booking, slot, status in rows
        }
        if wanted == self._signature(self.sudo().move_ids):
            return False
        bookings._propose_combined_runs(self.department_id)
        return True

    def action_reject(self):
        """The head of an affected department rejects the revision: every booking keeps its slot, and the same
        recalculation is not proposed again."""
        self._lock()
        for revision in self:
            if revision.status != "proposed":
                raise UserError(self.env._("Only a proposed plan revision can be rejected."))
            if not revision.move_ids._of_my_departments():
                raise AccessError(self.env._("Only the head of an affected department rejects its plan revision."))
            revision.sudo().status = "rejected"
            if revision.kind == "combine":
                # The next calculation leaves these runs where they stand and goes on with the others.
                self.env[MODEL_MACHINE_BOOKING].sudo()._queue_combining(revision.department_id)

    def _lock(self):
        """Write the revisions' rows, so that a concurrent decision on them conflicts and runs again."""
        if self.ids:
            self.env.cr.execute(
                SQL(
                    "UPDATE %s SET write_date = write_date WHERE id IN %s",
                    SQL.identifier(self._table),
                    tuple(sorted(self.ids)),
                )
            )

    def _apply_when_approved(self):
        """Move the bookings when no move is left to approve; the moves held back or in conflict stay in the revision's
        record, and the plan is recalculated around the new slots. A revision that can no longer be applied is
        replaced by the department's recalculation: True then; refused when the recalculation proposes it again."""
        self.ensure_one()
        revision = self.sudo()
        approved = revision.move_ids.filtered(lambda move: move.status == "approved")
        if not approved or revision.move_ids.filtered(lambda move: move.status == "proposed"):
            return False
        try:
            # The checks write nothing before they refuse.
            approved._apply()
            revision._after_moves()
        except UserError:
            self.env[MODEL_MACHINE_BOOKING].sudo()._plan(revision.department_id)
            if revision.status == "proposed":
                raise
            return True
        revision.status = "applied"
        self.env[MODEL_MACHINE_BOOKING].sudo()._plan(revision.department_id)
        if revision.kind == "combine":
            approved._notify_combined()
        else:
            approved._notify_moved()
        return False
