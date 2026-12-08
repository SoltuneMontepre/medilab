"""The E-commerce documents of invoicing, reconciliation and customer support that the assistant reads and changes,
named by their models since the assistant does not depend on E-commerce."""

MODEL_INVOICE_WIZARD = "sale.advance.payment.inv"
MODEL_INVOICE_ADJUSTMENT = "medilab.invoice.adjustment"
MODEL_RECONCILIATION_DAY = "medilab.reconciliation.day"
MODEL_DIFFERENCE_ACCEPT = "medilab.reconciliation.difference.accept"
MODEL_ACCOUNTING_OVERVIEW = "medilab.accounting.overview"
MODEL_SALES_TERMS = "medilab.customer.sales.terms"
MODEL_RATING = "rating.rating"

# The statuses an invoice list is narrowed to: a draft, posted and not paid, partly paid or paid, still owed, overdue.
INVOICE_LISTS = ("draft", "not_paid", "partial", "paid", "owed", "overdue")
INVOICE_KINDS = ("advance", "final", "adjustment")
# Odoo's payment states of an invoice that count as paid.
PAID_STATES = ("paid", "in_payment")
# The invoice kinds an adjustment corrects.
ADJUSTED_KINDS = ("advance", "final")
# Where a day stands: open or locked, and whether it can be locked.
DAY_STATUSES = ("open", "locked")
DAY_READINESS = ("attention", "ready", "locked")
# How a transfer of a reconciliation day compares with its payment, those that keep the day open first.
TRANSFER_ORDER = ("missing", "review", "difference", "accepted", "matched", "incomplete")

# The support request lists: those waiting for the person's answer, theirs, those nobody took and all they may read.
SUPPORT_LISTS = ("waiting", "mine", "untaken", "all")
SUPPORT_STATUSES = ("open", "answered", "closed")
SUPPORT_CLOSED = "closed"
COMMENT = "comment"
COMMENT_SUBTYPE = "mail.mt_comment"
FEEDBACK_MIN = 1
FEEDBACK_MAX = 5
