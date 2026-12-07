from datetime import datetime
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import date_utils, format_date

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_PAYMENT,
    MODEL_ACCOUNTING_OVERVIEW,
    MODEL_RECEIVABLE_REPORT,
)
from odoo.addons.sol_commerce.constants.xml_ids import (
    CASH_FLOW_REPORT_ACTION,
    INVOICE_ACTION,
    OUTSTANDING_REPORT_ACTION,
    PAYMENT_ACTION,
    RECONCILIATION_ACTION,
    REVENUE_REPORT_ACTION,
)
from odoo.addons.sol_commerce.models.invoicing.account_move import VIETNAM
from odoo.addons.sol_commerce.models.invoicing.account_payment import CONFIRMED_STATES
from odoo.addons.sol_laboratory.constants.models import MODEL_OVERVIEW
from odoo.addons.sol_laboratory.models.system.overview import (
    TONE_DANGER,
    TONE_INFO,
    TONE_MUTED,
    TONE_SUCCESS,
    TONE_WARNING,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_accounting_overview as AccountingOverviewBase
else:
    AccountingOverviewBase = object

SECTION_TODO = "todo"
SECTION_MONTH = "month"
SECTION_AGES = "ages"
TOTAL = "total"
AGE_TONES = {
    "not_due": TONE_INFO,
    "1_30": TONE_WARNING,
    "31_60": TONE_WARNING,
    "61_90": TONE_DANGER,
    "over_90": TONE_DANGER,
}
PAYMENT_TONES = {"draft": TONE_WARNING, "canceled": TONE_DANGER, "rejected": TONE_DANGER}
LATEST_PAYMENTS = 8
DRAFT_INVOICE = Domain("state", "=", "draft") & Domain("move_type", "=", "out_invoice")
OWED_INVOICE = (
    Domain("state", "=", "posted") & Domain("move_type", "=", "out_invoice") & Domain("amount_residual", ">", 0)
)


# Bảng Thông Tin Kế Toán
class AccountingOverview(models.AbstractModel, AccountingOverviewBase):
    _name = MODEL_ACCOUNTING_OVERVIEW
    _inherit = [MODEL_OVERVIEW]
    _description = "Accounting Overview"

    @api.model
    def get_overview_data(self):
        """What waits for the accountant, the month's money, what customers owe and the latest payments, each as far
        as the current person may open it."""
        sections = {}
        for section in self._overview_sections():
            tiles = []
            for tile in section["tiles"]:
                action = self._tile_window(tile)
                if action:
                    aggregates = ["__count", f"{tile['measure']}:sum"] if tile["measure"] else ["__count"]
                    count, *amounts = self.env[action.res_model]._read_group(
                        self._tile_domain(action, tile), aggregates=aggregates
                    )[0]
                    shown = {key: tile[key] for key in ("key", "label", "tone", "icon")}
                    tiles.append({**shown, "count": count, "amount": amounts[0] or 0 if amounts else None})
            if tiles:
                sections[section["key"]] = {"label": section["label"], "tiles": tiles}
        return {"sections": sections, "payments": self._latest_payments()}

    @api.model
    def _overview_sections(self):
        today = datetime.now(VIETNAM).date()
        month_start = fields.Date.to_string(date_utils.start_of(today, "month"))
        month_end = fields.Date.to_string(date_utils.end_of(today, "month"))
        this_month = Domain("date", ">=", month_start) & Domain("date", "<=", month_end)
        ages = dict(self.env[MODEL_RECEIVABLE_REPORT]._fields["age"]._description_selection(self.env))
        return [
            {
                "key": SECTION_TODO,
                "label": self.env._("To do"),
                "tiles": [
                    self._money_tile(
                        "payments_to_confirm",
                        self.env._("Payments to confirm"),
                        TONE_WARNING,
                        PAYMENT_ACTION,
                        [("state", "=", "draft")],
                        "amount_company_currency_signed",
                        icon="payments",
                    ),
                    self._money_tile(
                        "invoices_to_post",
                        self.env._("Invoices to post"),
                        TONE_WARNING,
                        INVOICE_ACTION,
                        DRAFT_INVOICE,
                        "amount_total_signed",
                        icon="receipt_long",
                    ),
                    self._money_tile(
                        "days_to_reconcile",
                        self.env._("Days to reconcile"),
                        TONE_WARNING,
                        RECONCILIATION_ACTION,
                        [("status", "=", "open")],
                        icon="account_balance",
                    ),
                    self._money_tile(
                        "overdue_invoices",
                        self.env._("Overdue invoices"),
                        TONE_DANGER,
                        INVOICE_ACTION,
                        OWED_INVOICE & Domain("invoice_date_due", "<", fields.Date.to_string(today)),
                        "amount_residual_signed",
                        icon="warning",
                    ),
                ],
            },
            {
                "key": SECTION_MONTH,
                "label": self.env._("This month"),
                "tiles": [
                    self._money_tile(
                        "invoiced", self.env._("Invoiced"), TONE_MUTED, REVENUE_REPORT_ACTION, this_month, "invoiced"
                    ),
                    self._money_tile(
                        "collected", self.env._("Collected"), TONE_MUTED, REVENUE_REPORT_ACTION, this_month, "collected"
                    ),
                    self._money_tile(
                        "received",
                        self.env._("Money received"),
                        TONE_MUTED,
                        CASH_FLOW_REPORT_ACTION,
                        this_month,
                        "amount",
                    ),
                ],
            },
            {
                "key": SECTION_AGES,
                "label": self.env._("Owed by age of the debt"),
                "tiles": [
                    self._money_tile(
                        TOTAL, self.env._("Total"), TONE_MUTED, OUTSTANDING_REPORT_ACTION, [], "amount_owed"
                    ),
                    *(
                        self._money_tile(
                            age, ages[age], tone, OUTSTANDING_REPORT_ACTION, [("age", "=", age)], "amount_owed"
                        )
                        for age, tone in AGE_TONES.items()
                    ),
                ],
            },
        ]

    @api.model
    def _money_tile(self, key, label, tone, action, domain, measure=None, icon=None):
        """A count that also sums `measure`, an amount in the company's currency, over the records it counts."""
        return {**self._tile(key, label, tone, action, domain), "measure": measure, "icon": icon}

    @api.model
    def _latest_payments(self):
        """The payments recorded last, pending ones included, for whoever may open the payments."""
        action = self._tile_window({"action": PAYMENT_ACTION})
        if not action:
            return []
        payments = self.env[MODEL_ACCOUNT_PAYMENT].search(
            self._tile_domain(action, {"domain": Domain.TRUE}), order="date desc, id desc", limit=LATEST_PAYMENTS
        )
        methods = dict(payments._fields["method"]._description_selection(self.env))
        states = dict(payments._fields["state"]._description_selection(self.env))
        return [
            {
                "id": payment.id,
                "date": format_date(self.env, payment.date),
                "customer": payment.partner_id.display_name or "",
                "method": methods.get(payment.method or "", ""),
                "amount": payment.amount_company_currency_signed,
                "status": states.get(payment.state or "", ""),
                "tone": PAYMENT_TONES.get(
                    payment.state or "", TONE_SUCCESS if payment.state in CONFIRMED_STATES else TONE_MUTED
                ),
            }
            for payment in payments
        ]
