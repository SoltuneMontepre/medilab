from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date

from odoo.addons.sol_commerce.constants.models import (
    MODEL_PAYMENT_TRANSACTION,
    MODEL_RECONCILIATION_DAY,
    MODEL_RECONCILIATION_DIFFERENCE_ACCEPT,
)
from odoo.addons.sol_commerce.models.invoicing.account_payment import CONFIRMED_STATES
from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_MIXIN, MODEL_PERMISSION_MIXIN
from odoo.addons.sol_laboratory.services.type_values import value_as

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_reconciliation_day as ReconciliationDayBase
else:
    ReconciliationDayBase = object

VIETNAM = ZoneInfo("Asia/Ho_Chi_Minh")


# Ngày đối soát
class ReconciliationDay(models.Model, ReconciliationDayBase):
    _name = MODEL_RECONCILIATION_DAY
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Reconciliation Day"
    _order = "day desc"
    # The accountant opens a day, posts what is missing and locks it. A locked day stays locked.
    _permission_actions = ("read", "create", "edit")

    if not TYPE_CHECKING:
        # The Vietnam calendar day being reconciled.
        day = fields.Date(required=True)
        # open until the accountant locks it.
        status = fields.Selection([("open", "Open"), ("locked", "Locked")], default="open", required=True)
        # The accountant who locked the day.
        locked_by_id = fields.Many2one("res.users", readonly=True, copy=False)
        # When the day was locked.
        locked_at = fields.Datetime(readonly=True, copy=False)
        # PayOS transactions whose transfer time in Vietnam falls on this day.
        transaction_ids = fields.Many2many(MODEL_PAYMENT_TRANSACTION, compute="_compute_transaction_ids")
        # Completed PayOS transfers of the day.
        transfer_count = fields.Integer(string="Transfers", compute="_compute_transaction_ids")
        # Completed transfers whose posted payment has the same amount.
        matched_count = fields.Integer(string="Matched", compute="_compute_transaction_ids")
        # Completed PayOS transfers of the day that have no payment yet.
        missing_payment_count = fields.Integer(string="Missing payments", compute="_compute_transaction_ids")
        # Transfers whose payment waits for the accountant to confirm or reject it.
        review_count = fields.Integer(string="Awaiting confirmation", compute="_compute_transaction_ids")
        # Rejected payments, overpayments and posted payments whose amount differs from the transfer.
        mismatch_count = fields.Integer(string="Differences", compute="_compute_transaction_ids")
        # Differences the accountant has not accepted yet.
        unaccepted_count = fields.Integer(string="Differences to accept", compute="_compute_transaction_ids")
        # Transfers that stop the day from being locked: missing payments, payments to confirm and open differences.
        attention_count = fields.Integer(string="Needs attention", compute="_compute_transaction_ids")
        # Whether the day can be locked: needs attention, ready or locked.
        readiness = fields.Selection(
            [("attention", "Needs attention"), ("ready", "Ready to lock"), ("locked", "Locked")],
            compute="_compute_transaction_ids",
        )
        # Company currency of the printed totals.
        currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
        # Sum of confirmed PayOS transfers on this day.
        transfer_total = fields.Monetary(
            string="Transfer total", compute="_compute_transaction_ids", currency_field="currency_id"
        )
        # Sum of the posted payments for those transfers.
        payment_total = fields.Monetary(
            string="Payment total", compute="_compute_transaction_ids", currency_field="currency_id"
        )
        # Confirmed transfers minus the posted payments for them.
        difference_total = fields.Monetary(
            string="Difference", compute="_compute_transaction_ids", currency_field="currency_id"
        )

    _day_unique = models.Constraint("UNIQUE(day)", "A day is reconciled once.")

    @api.depends("day")
    def _compute_display_name(self):
        for record in self:
            record.display_name = format_date(self.env, record.day) if record.day else ""

    @api.depends("day", "status")
    def _compute_transaction_ids(self):
        transactions = self.env[MODEL_PAYMENT_TRANSACTION]
        for record in self:
            found = transactions
            if record.day:
                found = transactions.search(
                    [
                        ("provider_code", "=", "payos"),
                        ("payos_transferred_at", ">=", record._start()),
                        ("payos_transferred_at", "<", record._end()),
                    ]
                )
            confirmed = found.filtered(lambda tx: tx.state == "done")
            states = [transaction._reconciliation_state() for transaction in found]
            record.transaction_ids = found
            record.transfer_count = len(confirmed)
            record.matched_count = states.count("matched")
            record.missing_payment_count = states.count("missing")
            record.review_count = states.count("review")
            record.mismatch_count = states.count("difference") + states.count("accepted")
            record.unaccepted_count = states.count("difference")
            record.attention_count = record.missing_payment_count + record.review_count + record.unaccepted_count
            if record.status == "locked":
                record.readiness = "locked"
            else:
                record.readiness = "attention" if record.attention_count else "ready"
            record.transfer_total = sum(transaction.amount for transaction in confirmed)
            record.payment_total = sum(
                payment.amount for payment in confirmed.payment_id if payment.state in CONFIRMED_STATES
            )
            record.difference_total = record.transfer_total - record.payment_total

    def action_open_transactions(self):
        """The day's transfers in one reconciliation state, named by the button's context."""
        self.ensure_one()
        state = self.env.context.get("reconciliation_state")
        transactions = self.transaction_ids.filtered(lambda tx: tx.reconciliation_state == state)
        return {
            "type": "ir.actions.act_window",
            "name": self.display_name,
            "res_model": MODEL_PAYMENT_TRANSACTION,
            "view_mode": "list",
            "views": [(self.env.ref("sol_commerce.view_reconciliation_transaction_list").id, "list")],
            "domain": [("id", "in", transactions.ids)],
        }

    def action_accept_differences(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Accept differences"),
            "res_model": MODEL_RECONCILIATION_DIFFERENCE_ACCEPT,
            "view_mode": "form",
            "target": "new",
            "context": {"default_day_id": self.id},
        }

    def action_post_missing_payments(self):
        """Record a payment for each completed PayOS transfer of the day that has none. A transfer to the order's current
        request is posted at once; a late one or one for an earlier request waits for the accountant."""
        self.ensure_one()
        missing = self.transaction_ids.filtered(lambda tx: tx.state == "done" and not tx.payment_id)
        for transaction in missing:
            transaction._create_online_payment()
        self.invalidate_recordset()
        return True

    def action_lock(self):
        self.ensure_one()
        if self.status == "locked":
            raise UserError(self.env._("This day is already locked."))
        self.invalidate_recordset()
        if self.missing_payment_count:
            raise UserError(self.env._("Create the missing payments before locking this day."))
        if self.review_count:
            raise UserError(self.env._("Confirm or reject the draft PayOS payments before locking this day."))
        if self.unaccepted_count:
            raise UserError(self.env._("Accept the amount differences before locking this day."))
        self.write({"status": "locked", "locked_by_id": self.env.user.id, "locked_at": fields.Datetime.now()})
        return True

    def action_print(self):
        """Print this day's PayOS totals. The report action is read for the accountant."""
        self.ensure_one()
        self.check_access("read")
        return self.env.ref("sol_commerce.action_report_reconciliation_day").sudo().report_action(self)

    def write(self, vals):
        if vals.get("status") == "open" and any(day.status == "locked" for day in self):
            raise UserError(self.env._("A locked day stays locked."))
        return super().write(vals)

    def _start(self):
        return datetime.combine(value_as(self.day, date), time.min, tzinfo=VIETNAM).astimezone(UTC).replace(tzinfo=None)

    def _end(self):
        return self._start() + timedelta(days=1)

    @api.model
    def _vietnam_day(self, moment):
        moment = moment or fields.Datetime.now()
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        return moment.astimezone(VIETNAM).date()

    @api.model
    def _day_is_locked(self, day):
        if not day:
            return False
        return bool(self.sudo().search_count([("day", "=", day), ("status", "=", "locked")]))

    @api.model
    def _payos_moment(self, value):
        """PayOS transactionDateTime is Vietnam local time. Store it as UTC."""
        if not isinstance(value, str) or not value:
            return False
        naive = False
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                naive = datetime.strptime(value[:19], pattern)
                break
            except ValueError:
                continue
        if not naive:
            return False
        return naive.replace(tzinfo=VIETNAM).astimezone(UTC).replace(tzinfo=None)
