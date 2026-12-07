"""Triggers and actions of the tasks that follow an order from its quotation to its sample collection, and an invoice to
its posting."""

QUOTATION_TRIGGER = "order_submitted"
QUOTATION_ACTION = "quote"
FOLLOW_UP_TRIGGER = "quotation_sent"
FOLLOW_UP_ACTION = "follow_up"
CONFIRMATION_TRIGGER = "quotation_accepted"
CONFIRMATION_ACTION = "confirm_order"
REVISION_TRIGGER = "quotation_declined"
REVISION_ACTION = "revise"
COLLECTION_START_TRIGGER = "order_confirmed"
COLLECTION_START_ACTION = "start_collection"
POSTING_TRIGGER = "invoice_drafted"
POSTING_ACTION = "post"
# Set while the system drafts an invoice it posts right away, so no posting task is created for it.
AUTO_POST_CONTEXT = "medilab_auto_post"
PAYMENT_REVIEW_TRIGGER = "payment_recorded"
PAYMENT_REVIEW_ACTION = "confirm_payment"
