from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import float_compare
from odoo.tools.misc import formatLang

from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER
from odoo.addons.sol_commerce.constants.notifications import EVENT_QUOTATION_APPROVAL_REQUESTED
from odoo.addons.sol_commerce.constants.settings import APPROVAL_DISCOUNT_PARAMETER, APPROVAL_TOTAL_PARAMETER
from odoo.addons.sol_commerce.constants.tasks import QUOTATION_APPROVAL_ACTION, QUOTATION_APPROVAL_TRIGGER
from odoo.addons.sol_commerce.constants.xml_ids import ALL_ORDERS_GROUP
from odoo.addons.sol_laboratory.constants.approvals import (
    DECISION_SIGNED,
    STATE_APPROVED,
    STATE_NONE,
    STATE_REJECTED,
    STATE_REQUESTED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_LEVEL,
    MODEL_IR_CONFIG_PARAMETER,
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
    MODEL_TASK,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderApprovalBase
else:
    SaleOrderApprovalBase = object

# What the order form shows of the approval of a quotation that is not sent yet.
APPROVAL_NEEDED = "needed"
# What only requesting, signing and declining the approval write.
APPROVAL_FIELDS = frozenset({"approval_status", "approved_discount", "approved_total"})


# Đơn Hàng: a quotation above the Head of Sales's thresholds is signed through its approval chain before it is sent.
class SaleOrderApproval(models.Model, SaleOrderApprovalBase):
    _inherit = MODEL_SALE_ORDER

    if not TYPE_CHECKING:
        # none, requested, approved or rejected: where the approval of the quotation stands.
        approval_status = fields.Selection(
            [
                (STATE_NONE, "Not requested"),
                (STATE_REQUESTED, "Requested"),
                (STATE_APPROVED, "Approved"),
                (STATE_REJECTED, "Declined"),
            ],
            required=True,
            default=STATE_NONE,
            copy=False,
        )
        # The discount share, in percent, and the total with VAT the approval was given for; more needs it again.
        approved_discount = fields.Float(copy=False, readonly=True)
        approved_total = fields.Monetary(copy=False, readonly=True)
        # What the form shows: the quotation needs approval, its approval is requested, approved or declined; empty
        # when it needs none.
        quotation_approval = fields.Selection(
            [
                (APPROVAL_NEEDED, "Needs approval"),
                (STATE_REQUESTED, "Requested"),
                (STATE_APPROVED, "Approved"),
                (STATE_REJECTED, "Declined"),
            ],
            string="Approval",
            compute="_compute_quotation_approval",
        )
        # The role whose signature the quotation waits for while it needs approval.
        approval_waiting_for = fields.Char(string="Waiting for", compute="_compute_quotation_approval")

    def write(self, vals):
        if APPROVAL_FIELDS & set(vals) and not self.env.su:
            raise AccessError(
                self.env._("The approval of a quotation changes only by requesting, signing or declining it.")
            )
        return super().write(vals)

    @api.depends(
        "approval_status", "state", "user_id", "amount_total", "order_line.price_subtotal", "order_line.discount"
    )
    def _compute_quotation_approval(self):
        for order in self:
            value = order._quotation_approval_value()
            order.quotation_approval = value
            waiting = value in (APPROVAL_NEEDED, STATE_REQUESTED)
            order.approval_waiting_for = order._approval_signing_level().role_id.name if waiting else False

    def _quotation_approval_value(self):
        status = self.approval_status
        if self.state == "draft" and status == STATE_REQUESTED:
            return STATE_REQUESTED
        if self.state == "draft" and self._approval_needed():
            return STATE_REJECTED if status == STATE_REJECTED else APPROVAL_NEEDED
        return STATE_APPROVED if status == STATE_APPROVED else False

    def _approval_signing_level(self):
        """The level that signs next, or the last one while the approval it gave no longer covers the quotation."""
        order = self._origin
        if not order.id:
            return self.env[MODEL_APPROVAL_LEVEL]
        levels = order._approval_levels()
        signed = order._approval_open_rows().filtered(lambda row: row.decision == DECISION_SIGNED)
        return (levels - signed.level_id)[:1] or levels[-1:]

    def _approval_figures(self):
        """The quotation's discount share, in percent, and its total with VAT. The share is the larger of a line's
        discount and what every discount takes off the catalog prices, before VAT."""
        self.ensure_one()
        lines = self._catalog_lines()
        listed = self.catalog_total
        after = sum(lines.mapped("price_subtotal")) + sum(self._discount_lines().mapped("price_subtotal"))
        whole = (listed - after) / listed * 100 if listed else 0.0
        return max([whole, *lines.mapped("discount")]), self.amount_total

    def _approval_needed(self):
        """True when the quotation is above a threshold of the Head of Sales, its salesperson is not the Head of Sales
        and no approval covers the figures above a threshold."""
        self.ensure_one()
        if self.state != "draft" or (self.user_id and self.user_id.has_group(ALL_ORDERS_GROUP)):
            return False
        discount, total = self._approval_figures()
        discount_above, total_above = self._exceeded_approval_thresholds(discount, total)
        if not (discount_above or total_above):
            return False
        approved = self.approval_status == STATE_APPROVED
        discount_covered = (
            not discount_above or float_compare(discount, self.approved_discount, precision_digits=2) <= 0
        )
        total_covered = not total_above or self.currency_id.compare_amounts(total, self.approved_total) <= 0
        return not (approved and discount_covered and total_covered)

    def _exceeded_approval_thresholds(self, discount, total):
        params = self.env[MODEL_IR_CONFIG_PARAMETER].sudo()
        discount_limit = params.get_float(APPROVAL_DISCOUNT_PARAMETER)
        total_limit = params.get_float(APPROVAL_TOTAL_PARAMETER)
        return (
            bool(discount_limit) and float_compare(discount, discount_limit, precision_digits=2) > 0,
            bool(total_limit) and self.currency_id.compare_amounts(total, total_limit) > 0,
        )

    def _quotation_approval_summary(self):
        self.ensure_one()
        discount, total = self._approval_figures()
        discount_above, total_above = self._exceeded_approval_thresholds(discount, total)
        if discount_above and total_above:
            reason = self.env._("The discount and total exceed their approval thresholds.")
        elif discount_above:
            reason = self.env._("The discount exceeds its approval threshold.")
        elif total_above:
            reason = self.env._("The total exceeds its approval threshold.")
        else:
            reason = self.env._("The quotation is awaiting approval.")
        figures = self.env._(
            "%(order)s · Discount: %(discount)s%% · Total: %(total)s",
            order=self.name,
            discount=formatLang(self.env, discount, digits=2),
            total=self.currency_id.format(total),
        )
        return f"{figures}\n{reason}"

    def action_request_approval(self):
        """Ask the approval chain to sign the quotation: the first time, after a decline, or after a change beyond the
        figures it approved."""
        self.ensure_one()
        self.check_access("write")
        if self.quotation_approval not in (APPROVAL_NEEDED, STATE_REJECTED):
            raise UserError(self.env._("This quotation needs no approval now."))
        if not self._approval_chain():
            raise UserError(self.env._("Quotations have no approval chain; ask the administrator to set one up."))
        order = self.sudo()
        if order.approval_status != STATE_NONE:
            order._approval_restart()
        order._approval_set_state(STATE_REQUESTED)
        return True

    def _check_quotation_can_be_sent(self):
        super()._check_quotation_can_be_sent()
        if self._approval_needed():
            raise UserError(
                self.env._(
                    "The discount or total of %s is above the approval thresholds, so it is sent once %s approves it.",
                    self.name,
                    self._approval_signing_level().role_id.name or self.env._("the Head of Sales"),
                )
            )

    def _approval_check_actor(self, rejecting=False):
        if self.approval_status != STATE_REQUESTED or self.state != "draft":
            raise UserError(self.env._("Only a quotation whose approval is requested can be approved or declined."))
        return super()._approval_check_actor(rejecting)

    def _approval_requester(self):
        self.ensure_one()
        return self.env[MODEL_PERSON].sudo().search([("user_id", "=", self.user_id.id)], limit=1)

    def _approval_process_completed(self):
        return self.state != "draft"

    def _approval_record(self, level, decision, reason=False):
        # A signature does the work of its level's task, so the task is done for the signer before the next level's opens.
        super()._approval_record(level, decision, reason)
        if decision == DECISION_SIGNED:
            self.env[MODEL_TASK]._close_for_document(self, QUOTATION_APPROVAL_ACTION)

    def _approval_set_state(self, state):
        values = {"approval_status": state}
        if state == STATE_APPROVED:
            discount, total = self._approval_figures()
            values.update(approved_discount=discount, approved_total=total)
        self.write(values)
        tasks = self.env[MODEL_TASK]
        if state == STATE_REQUESTED:
            tasks._cancel_for_document(self, QUOTATION_APPROVAL_ACTION)
            role = self._approval_signing_level().role_id
            task = tasks._create_for_event(QUOTATION_APPROVAL_TRIGGER, document=self, role=role)
            self._notify_approval_requested(task)
        elif state in (STATE_APPROVED, STATE_REJECTED):
            tasks._close_for_document(self, QUOTATION_APPROVAL_ACTION)
        elif state == STATE_NONE:
            tasks._cancel_for_document(self, QUOTATION_APPROVAL_ACTION)
        if state == STATE_APPROVED:
            self._approval_notify(self.env._("The quotation is approved and can be sent."))

    def _notify_approval_requested(self, task):
        """Notify the active holders of the signing level's role (or the task's role) that a quotation needs approval."""
        self.ensure_one()
        role = self._approval_signing_level().role_id or task[:1].role_id
        people = role.sudo().person_ids.filtered(lambda person: bool(person.active and person.user_id))
        partners = people.user_id.partner_id - self.env.user.partner_id
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_QUOTATION_APPROVAL_REQUESTED,
            self.sudo(),
            f"quotation_approval:{self.id}:{self.document_version}:{self._approval_signing_level().id}:requested",
            lambda env: env._(
                "Quotation %(order)s of %(customer)s needs your approval before it can be sent.",
                order=self.name,
                customer=self.customer_id.name,
            ),
            subject=self.name,
            partners=partners,
        )

    def _approval_notify_rejected(self, reason):
        self._approval_notify(self.env._("The approval of the quotation was declined: %s", reason))

    def _approval_notify(self, body):
        """Tell the salesperson on the order."""
        self.ensure_one()
        self.sudo().message_post(
            body=body,
            partner_ids=self.user_id.partner_id.ids,
            message_type="comment",
            subtype_xmlid="mail.mt_comment",
        )
