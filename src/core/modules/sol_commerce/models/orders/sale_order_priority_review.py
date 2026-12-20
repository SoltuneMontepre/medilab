import hashlib
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import format_date

from odoo.addons.sol_commerce.constants.models import MODEL_PRIORITY_REVIEW, MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.priority import (
    IMPACT_SELECTION,
    PATH_DIRECT,
    PATH_REVIEW,
    PATH_SELECTION,
    REVIEW_APPROVED,
    REVIEW_PENDING,
    REVIEW_REFUSED,
    REVIEW_SELECTION,
    REVIEWED_IMPACTS,
)
from odoo.addons.sol_commerce.models.orders.sale_order_priority import PRIORITY_FIELDS, SYNCING_PRIORITY
from odoo.addons.sol_laboratory.constants.feasibility import IMPACT_INFEASIBLE, IMPACT_NONE, IMPACTS
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REQUEST

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderPriorityReviewBase
else:
    SaleOrderPriorityReviewBase = object

# The fields only checking the schedule, the review and deciding the request write.
ASSESSMENT_FIELDS = (
    "priority_impact",
    "priority_earliest_date",
    "priority_signature",
    "priority_checked_on",
    "priority_review_status",
    "priority_review_note",
)


# Đơn Hàng: what accepting a priority request does to the laboratory's work, and who decided it. Sales sees the impact
# as a category and the earliest date; the work it moves is on the Head of Laboratory's review.
class SaleOrderPriorityReview(models.Model, SaleOrderPriorityReviewBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # What accepting the request does to the laboratory's work, from the last check of the schedule.
        priority_impact = fields.Selection(IMPACT_SELECTION, string="Schedule Impact", readonly=True, copy=False)
        # The earliest date the laboratory can return the results, from the last check.
        priority_earliest_date = fields.Date(string="Earliest Date", readonly=True, copy=False)
        # What the order's tests and dates were when the schedule was checked, to tell a stale check.
        priority_signature = fields.Char(readonly=True, copy=False)
        # The day the schedule was last checked, since a check from an earlier day no longer holds.
        priority_checked_on = fields.Date(string="Schedule Checked on", readonly=True, copy=False)
        # Where the Head of Laboratory's review of the request stands; empty when none was asked for.
        priority_review_status = fields.Selection(
            REVIEW_SELECTION, string="Head of Laboratory Review", readonly=True, copy=False
        )
        # What the Head of Laboratory told Sales with the decision.
        priority_review_note = fields.Text(string="Note from the Head of Laboratory", readonly=True, copy=False)
        # How the accepted request was decided: by Sales alone, or after the Head of Laboratory approved it.
        priority_approval_path = fields.Selection(PATH_SELECTION, string="Approval Path", readonly=True, copy=False)
        # The Head of Laboratory who approved the request.
        priority_approved_by_id = fields.Many2one(
            "res.users", string="Priority Approved by", readonly=True, copy=False, ondelete="set null"
        )
        # When the Head of Laboratory approved it.
        priority_approved_at = fields.Datetime(string="Priority Approved on", readonly=True, copy=False)
        # One sentence telling Sales what happens next with the request.
        priority_outcome = fields.Char(compute="_compute_priority_outcome")
        # How the priority card shows the sentence: success, warning or danger.
        priority_outcome_tone = fields.Char(compute="_compute_priority_outcome")
        # What Sales can do now: check the schedule, ask the Head of Laboratory, or accept.
        priority_next = fields.Selection(
            [("check", "Check"), ("review", "Ask"), ("wait", "Wait"), ("accept", "Accept"), ("offer", "Offer")],
            compute="_compute_priority_outcome",
        )
        # Whether the order changed since the schedule was checked, so the last answer no longer holds.
        priority_stale = fields.Boolean(compute="_compute_priority_outcome")

    @api.depends(
        "priority_request",
        "priority_impact",
        "priority_earliest_date",
        "priority_review_status",
        "priority_review_note",
        "priority_approval_path",
        "priority_signature",
        "priority_checked_on",
        "requested_date",
        "expected_collection_date",
        "order_line.parameter_method_id",
        "order_line.sample_id",
        "product_line_ids.product_id",
        "product_line_ids.sample_type_id",
        "product_line_ids.parameter_method_id",
        "state",
    )
    def _compute_priority_outcome(self):
        for order in self:
            order.priority_stale = order._priority_check_stale()
            order.priority_outcome, order.priority_outcome_tone, order.priority_next = order._priority_outcome()

    def _priority_check_stale(self):
        """Whether the order's tests or dates changed since the schedule was checked, before it is even saved, or the
        check is from an earlier day while no review of it waits or was approved."""
        self.ensure_one()
        if self.priority_request != "requested" or not self.priority_impact or not self.priority_signature:
            return False
        if self._priority_signature() != self.priority_signature:
            return True
        reviewed = self.priority_review_status in (REVIEW_PENDING, REVIEW_APPROVED)
        checked_on = self.priority_checked_on
        return not reviewed and (not checked_on or checked_on < fields.Date.context_today(self))

    def _priority_outcome(self):
        """The priority card's sentence, its tone and what Sales can do next: while the request waits for Sales, and how
        it was accepted once it is."""
        self.ensure_one()
        _ = self.env._
        if self.priority_request == "accepted" and self.priority_approval_path:
            return self._priority_accepted_text(), "success", False
        if self.priority_request != "requested" or self.state != "draft" or not self.requested_date:
            return False, False, False
        requested = format_date(self.env, self.requested_date)
        earliest = self.priority_earliest_date and format_date(self.env, self.priority_earliest_date)
        status, impact = self.priority_review_status, self.priority_impact
        if not impact or self.priority_stale:
            return _("Check the schedule to see whether the laboratory can meet %s.", requested), "warning", "check"
        if status == REVIEW_PENDING:
            return (
                _(
                    "The Head of Laboratory is checking whether %s can be met; the quotation can be sent once you "
                    "accept or decline the request.",
                    requested,
                ),
                "warning",
                "wait",
            )
        if status == REVIEW_APPROVED:
            if impact == IMPACT_INFEASIBLE and earliest:
                text = _(
                    "The Head of Laboratory approved returning the results on %(earliest)s instead of %(requested)s; "
                    "accept or decline it.",
                    earliest=earliest,
                    requested=requested,
                )
            else:
                text = _("The Head of Laboratory approved %s; accept or decline it.", requested)
            return text, "success", "accept"
        if status == REVIEW_REFUSED:
            if earliest:
                text = _(
                    "The Head of Laboratory did not approve %(requested)s; offer the customer %(earliest)s.",
                    requested=requested,
                    earliest=earliest,
                )
            else:
                text = _("The Head of Laboratory did not approve %s; decline the priority request.", requested)
            return text, "danger", "offer"
        if impact == IMPACT_NONE:
            return _("The laboratory can meet %s.", requested), "success", "accept"
        if impact == IMPACT_INFEASIBLE:
            if earliest:
                text = _(
                    "Cannot meet %(requested)s. Earliest available: %(earliest)s.",
                    requested=requested,
                    earliest=earliest,
                )
            else:
                text = _("Cannot meet %s.", requested)
            return text, "danger", "offer"
        return (
            _("Meeting %s moves other scheduled work.", requested),
            "warning",
            "review",
        )

    def _priority_accepted_text(self):
        """How the accepted request was decided, with the return date the order now promises."""
        self.ensure_one()
        date = format_date(self.env, self.committed_date)
        if self.priority_approval_path == PATH_REVIEW:
            return self.env._(
                "Priority accepted with the Head of Laboratory's approval. The confirmed return date is %s.", date
            )
        return self.env._("Priority accepted. The confirmed return date is %s.", date)

    def _priority_signature(self):
        """What the check depends on: the tests the order brings, with their samples and ways, and its dates."""
        self.ensure_one()
        items = sorted((str(key), way.id) for key, way, _sample_type in self._test_items())
        source = repr((items, str(self.requested_date), str(self.expected_collection_date)))
        return hashlib.sha256(source.encode()).hexdigest()

    def _priority_assessment(self):
        """The laboratory's answer for the requested date: the impact, the earliest date, the reason group and the rows
        of what it places and moves. It only reads."""
        self.ensure_one()
        order = self.sudo()
        requests = self.env[MODEL_TEST_REQUEST].sudo()
        items = [(key, way) for key, way, _sample_type in order._test_items()]
        runs = requests._priority_runs(items, order._collection_start(order.expected_collection_date))
        return requests._classify_priority(runs, order.requested_date)

    def _store_priority_assessment(self, result):
        self.ensure_one()
        self.sudo().with_context(**{SYNCING_PRIORITY: True}).write(
            {
                "priority_impact": result["impact"],
                "priority_earliest_date": result["date"] or False,
                "priority_signature": self._priority_signature(),
                "priority_checked_on": fields.Date.context_today(self),
            }
        )

    def _check_priority_request(self):
        self.ensure_one()
        if self.priority_request != "requested" or not self.requested_date or self.state != "draft":
            raise UserError(self.env._("Only a priority request with a requested date can be checked."))
        incomplete = self._incomplete()
        if incomplete:
            raise UserError(incomplete)

    def action_check_priority(self):
        """Check what meeting the requested date does to the laboratory's work, and keep the answer for Sales."""
        self.check_access("write")
        for order in self:
            order._check_priority_request()
            result = order._priority_assessment()
            order._clear_priority_review()
            order._store_priority_assessment(result)
            order._post_priority_note(
                self.env._(
                    "Schedule checked for %(date)s: %(impact)s.",
                    date=format_date(self.env, order.requested_date),
                    impact=order._priority_impact_label(result["impact"]),
                )
            )
        return True

    def action_request_priority_review(self):
        """Ask the Head of Laboratory to review the changes meeting the requested date makes."""
        self.check_access("write")
        reviews = self.env[MODEL_PRIORITY_REVIEW].sudo()
        for order in self:
            order._check_priority_request()
            if order.priority_impact not in REVIEWED_IMPACTS or order.priority_review_status == REVIEW_PENDING:
                raise UserError(self.env._("This priority request needs no review now."))
            result = order._priority_assessment()
            order._store_priority_assessment(result)
            review = reviews.create(
                {
                    "order_id": order.id,
                    "requested_by_id": self.env.uid,
                    "requested_date": order.requested_date,
                    "earliest_date": result["date"] or False,
                    "impact": result["impact"],
                    "move_ids": [fields.Command.create(values) for values in reviews._move_values(result["rows"])],
                }
            )
            review._create_task()
            order.sudo().with_context(**{SYNCING_PRIORITY: True}).write(
                {"priority_review_status": REVIEW_PENDING, "priority_review_note": False}
            )
            order._post_priority_note(self.env._("Sent to the Head of Laboratory for approval."))
        return True

    def action_accept_priority(self):
        """Accept the customer's priority request after checking the schedule once more. A request that fits the
        schedule is accepted directly; one the Head of Laboratory approved is accepted while the schedule is no worse
        than what was approved, for the date approved. Otherwise the new answer is kept and Sales is told to look at
        it."""
        self.check_access("write")
        stale = self.browse()
        for order in self:
            order._check_priority_request()
            result = order._priority_assessment()
            approved = order.priority_review_status == REVIEW_APPROVED
            review = order._priority_reviews().filtered(lambda item: item.status == REVIEW_APPROVED)[:1]
            promised = order._priority_promised_date(result, review if approved else review.browse())
            if promised:
                order.sudo().with_context(**{SYNCING_PRIORITY: True}).write(
                    {
                        "priority_approval_path": PATH_REVIEW if approved else PATH_DIRECT,
                        "priority_approved_by_id": review.decided_by_id.id if approved else False,
                        "priority_approved_at": review.decided_at if approved else False,
                    }
                )
                order.write({"priority_request": "accepted", "committed_date": promised})
                order._post_priority_note(order._priority_accepted_text())
                continue
            order._clear_priority_review()
            order._store_priority_assessment(result)
            stale |= order
        self._sync_priority()
        if stale:
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "type": "warning",
                    "sticky": True,
                    "message": self.env._(
                        "The schedule changed since it was checked, so the request was not accepted. Read the new "
                        "answer on the order."
                    ),
                    "next": {"type": "ir.actions.client", "tag": "soft_reload"},
                },
            }
        return True

    def _priority_promised_date(self, result, review):
        """The date accepting the request promises from a new check and the approved review, if any: the requested
        date when it fits the schedule, or when the Head of Laboratory approved it and the schedule is no worse; the
        approved later date of a request that cannot be met while the new check still cannot meet the requested date
        and reaches the approved one. False otherwise, as when the requested date can now be met by moving work the
        Head of Laboratory did not see."""
        self.ensure_one()
        if result["impact"] == IMPACT_NONE:
            return self.requested_date
        if not review or self._priority_signature() != self.priority_signature:
            return False
        approved_impact = self.priority_impact or IMPACT_INFEASIBLE
        if approved_impact != IMPACT_INFEASIBLE:
            no_worse = IMPACTS.index(result["impact"]) <= IMPACTS.index(approved_impact)
            return self.requested_date if no_worse else False
        reached = result["date"] and review.earliest_date and result["date"] <= review.earliest_date
        return review.earliest_date if result["impact"] == IMPACT_INFEASIBLE and reached else False

    def action_decline_priority(self):
        """Decline the priority request; the schedule stays as it is and the surcharge goes."""
        self.check_access("write")
        orders = self.filtered(lambda order: order.priority_request == "requested")
        for order in orders:
            order._priority_reviews()._cancel()
            order._post_priority_note(self.env._("Priority declined."))
        orders.write({"priority_request": "declined"})
        self._sync_priority()
        return True

    def action_offer_earliest_date(self):
        """Put the earliest date the laboratory can meet as the requested date, for the customer to agree."""
        self.check_access("write")
        for order in self:
            if not order.priority_earliest_date:
                raise UserError(self.env._("Check the schedule first to know the earliest date."))
            order._check_requested_date(order.priority_earliest_date)
            order.write({"requested_date": order.priority_earliest_date})
        return True

    def action_send_quotation(self):
        # The quotation promises one date, so Sales decides a priority request before sending it.
        if self.filtered(lambda order: order.state == "draft" and order.priority_request == "requested"):
            raise UserError(self.env._("Accept or decline the priority request before sending the quotation."))
        return super().action_send_quotation()

    def _cancel_order(self):
        result = super()._cancel_order()
        self._priority_reviews()._cancel()
        return result

    def _priority_reviews(self):
        return self.env[MODEL_PRIORITY_REVIEW].sudo().search([("order_id", "in", self.ids)])

    def _clear_priority_review(self):
        """Forget the check and cancel a waiting review, as when the order changes."""
        self._priority_reviews()._cancel()
        self.sudo().with_context(**{SYNCING_PRIORITY: True}).write(dict.fromkeys(ASSESSMENT_FIELDS, False))

    def _priority_review_decided(self, review):
        """Keep the Head of Laboratory's decision on the order and tell the salesperson."""
        self.ensure_one()
        self.with_context(**{SYNCING_PRIORITY: True}).write(
            {"priority_review_status": review.status, "priority_review_note": review.decision_note}
        )
        if review.status == REVIEW_APPROVED and review.impact == IMPACT_INFEASIBLE and review.earliest_date:
            body = self.env._(
                "The Head of Laboratory approved returning the results on %(earliest)s instead of %(requested)s; "
                "accept or decline the priority request.",
                earliest=format_date(self.env, review.earliest_date),
                requested=format_date(self.env, review.requested_date),
            )
        elif review.status == REVIEW_APPROVED:
            body = self.env._(
                "The Head of Laboratory approved %s; accept or decline the priority request.",
                format_date(self.env, review.requested_date),
            )
        else:
            body = self.env._(
                "The Head of Laboratory did not approve %(date)s: %(note)s",
                date=format_date(self.env, review.requested_date),
                note=review.decision_note,
            )
        self._post_priority_note(body, notify=True)

    def _post_priority_note(self, body, notify=False):
        self.ensure_one()
        self.sudo().message_post(
            body=body,
            author_id=self.env.ref("base.partner_root").id,
            partner_ids=self.user_id.partner_id.ids if notify else [],
            message_type="comment" if notify else "notification",
            subtype_xmlid="mail.mt_comment" if notify else "mail.mt_note",
        )

    def _priority_impact_label(self, impact):
        return dict(self._fields["priority_impact"]._description_selection(self.env)).get(impact, "")

    def write(self, vals):
        checked = (
            self.filtered(lambda order: order.priority_request == "requested" and bool(order.priority_impact))
            if not self.env.context.get(SYNCING_PRIORITY) and PRIORITY_FIELDS & set(vals)
            else self.browse()
        )
        result = super().write(vals)
        # A changed order, date or pickup day needs the schedule checked again.
        if checked:
            checked._clear_priority_review()
        if not self.env.context.get(SYNCING_PRIORITY) and PRIORITY_FIELDS & set(vals):
            for order in self:
                if (
                    order.priority_request == "requested"
                    and order.requested_date
                    and order.state == "draft"
                    and order.expected_collection_date
                    and not order._incomplete()
                ):
                    order._store_priority_assessment(order._priority_assessment())
        return result
