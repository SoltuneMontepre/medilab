"""Triggers and actions of the tasks that follow an order to its quotation and its acceptance, and an invoice to its
posting."""

QUOTATION_TRIGGER = "order_submitted"
QUOTATION_ACTION = "quote"
QUOTATION_APPROVAL_TRIGGER = "quotation_approval_requested"
QUOTATION_APPROVAL_ACTION = "approve_quotation"
FOLLOW_UP_TRIGGER = "quotation_sent"
FOLLOW_UP_ACTION = "follow_up"
POSTING_TRIGGER = "invoice_drafted"
POSTING_ACTION = "post"
# Set while the system drafts an invoice it posts right away, so no posting task is created for it.
AUTO_POST_CONTEXT = "medilab_auto_post"
PAYMENT_REVIEW_TRIGGER = "payment_recorded"
PAYMENT_REVIEW_ACTION = "confirm_payment"
