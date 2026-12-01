"""What a customer's portal home shows: the documents that wait for the customer, the latest orders and the figures of
their documents. Every record is read with full rights within the customer's own documents."""

from datetime import timedelta
from urllib.parse import urlsplit

from odoo import fields
from odoo.fields import Domain

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_MOVE,
    MODEL_PAYMENT_REQUEST,
    MODEL_SALE_ORDER,
    MODEL_SUPPORT_REQUEST,
)
from odoo.addons.sol_commerce.constants.orders import (
    QUOTATION_SENT,
    STATUS_QUOTED,
    STATUS_SUBMITTED,
    STATUS_TESTING,
    STATUS_WAITING,
)
from odoo.addons.sol_commerce.constants.support import SUPPORT_CLOSED
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_REPORT

# Days an issued test report stays among the documents that wait for the customer.
NEW_REPORT_DAYS = 7
RECENT_ORDERS = 5
# Rows of each kind Needs your action shows before the others of that kind are folded.
SHOWN_PER_KIND = 2
IN_PROGRESS = (STATUS_SUBMITTED, STATUS_QUOTED, STATUS_WAITING, STATUS_TESTING)
# The pages of the cards the figures replace, and of the overdue invoice warning that an action row replaces.
FIGURE_PAGES = ("/orders", "/my/test-reports", "/my/invoices", "/support")
INVOICES_PAGE = "/my/invoices"


def customer_home(env, documents, alerts):
    """The values of the customer's sections of the portal home. The cards and the warning these sections replace are
    left out of the documents and the alerts."""
    user = env.user
    orders = env[MODEL_SALE_ORDER]
    order_domain = Domain(orders._portal_orders_domain(user))
    balances = _balance_requests(env, order_domain)
    invoices = _unpaid_invoices(env, user)
    overdue = [invoice for invoice in invoices if _is_overdue(invoice)]
    actions = [
        *({"kind": "invoice", "record": invoice, "overdue": True} for invoice in overdue),
        *({"kind": "quotation", "record": order} for order in _quotations_to_accept(env, order_domain)),
        *({"kind": "payment", "record": request} for request in balances),
        *({"kind": "invoice", "record": invoice, "overdue": False} for invoice in invoices if invoice not in overdue),
        *({"kind": "report", "record": report} for report in _new_reports(env, user)),
    ]
    shown = {}
    for action in actions:
        shown[action["kind"]] = shown.get(action["kind"], 0) + 1
        action["folded"] = shown[action["kind"]] > SHOWN_PER_KIND
    company = env.company
    owed = sum(_in_company_currency(company, request, request.remaining_amount) for request in balances)
    owed += sum(_in_company_currency(company, invoice, invoice.amount_owed) for invoice in invoices)
    reports = env[MODEL_TEST_REPORT]
    commercial = user.partner_id.commercial_partner_id
    return {
        "home_documents": [card for card in documents if _page(card) not in FIGURE_PAGES],
        "home_alerts": [alert for alert in alerts if _page(alert) != INVOICES_PAGE],
        "home_actions": actions,
        "home_folded_actions": sum(action["folded"] for action in actions),
        "home_recent_orders": orders._portal_orders(user, limit=RECENT_ORDERS),
        "home_figures": {
            "orders": orders.sudo().search_count(order_domain & Domain("customer_status", "in", IN_PROGRESS)),
            "reports": reports.sudo().search_count(reports._portal_domain(user)),
            "owed": owed,
            "support": env[MODEL_SUPPORT_REQUEST]
            .sudo()
            .search_count([("customer_id.partner_id", "=", commercial.id), ("status", "!=", SUPPORT_CLOSED)]),
        },
        "home_currency": company.currency_id,
        "home_salesperson": orders.sudo()
        .search(order_domain & Domain("user_id", "!=", False), order="listed_at desc, id desc", limit=1)
        .user_id,
    }


def _page(card):
    return urlsplit(card["entry"].url or "").path


def _quotations_to_accept(env, order_domain):
    """The orders whose latest quotation was sent and can still be accepted, the nearest deadline first."""
    now = fields.Datetime.now()
    orders = (
        env[MODEL_SALE_ORDER]
        .sudo()
        .search(
            order_domain
            & Domain("state", "not in", ("draft", "cancel"))
            & Domain("quotation_ids.status", "=", QUOTATION_SENT),
            order="payment_deadline, id",
        )
    )
    return orders.filtered(
        lambda order: (
            order._latest_quotation().status == QUOTATION_SENT
            and not (order.payment_deadline and order.payment_deadline < now)
        )
    )


def _balance_requests(env, order_domain):
    """The balance payment requests that still take a payment."""
    requests = (
        env[MODEL_PAYMENT_REQUEST]
        .sudo()
        .search([("kind", "=", "balance"), ("state", "=", "open"), ("order_id", "any", order_domain)], order="id")
    )
    return requests.filtered(lambda request: request._takes_payments() and request.remaining_amount)


def _unpaid_invoices(env, user):
    """The customer's posted invoices that still owe money, with what their raising adjustments add, the earliest due
    first."""
    commercial = user.partner_id.commercial_partner_id
    unpaid = Domain("amount_residual", ">", 0) | Domain(
        "raising_adjustment_ids", "any", [("state", "=", "posted"), ("amount_residual", ">", 0)]
    )
    invoices = (
        env[MODEL_ACCOUNT_MOVE]
        .sudo()
        .search(
            Domain(
                [
                    ("move_type", "=", "out_invoice"),
                    ("state", "=", "posted"),
                    ("commercial_partner_id", "=", commercial.id),
                    ("adjusted_invoice_id", "=", False),
                ]
            )
            & unpaid,
            order="invoice_date_due, id",
        )
    )
    return invoices.filtered(lambda invoice: invoice.amount_owed > 0)


def _is_overdue(invoice):
    return invoice.is_overdue or any(invoice.raising_adjustment_ids.mapped("is_overdue"))


def _new_reports(env, user):
    reports = env[MODEL_TEST_REPORT]
    since = fields.Datetime.now() - timedelta(days=NEW_REPORT_DAYS)
    return reports.sudo().search(
        reports._portal_domain(user) & Domain("issued_at", ">=", since), order="issued_at desc, id desc"
    )


def _in_company_currency(company, record, amount):
    return record.currency_id._convert(amount, company.currency_id, company, fields.Date.today())
