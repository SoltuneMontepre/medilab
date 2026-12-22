"""Triggers and actions of the tasks that follow an order from its quotation to its sample collection and its final
invoice, a payment to its confirmation or, once rejected, to the next one, an invoice to its posting, and a
self-registered customer to the review of its possible duplicate."""

QUOTATION_TRIGGER = "order_submitted"
QUOTATION_ACTION = "quote"
QUOTATION_APPROVAL_TRIGGER = "quotation_approval_requested"
QUOTATION_APPROVAL_ACTION = "approve_quotation"
FOLLOW_UP_TRIGGER = "quotation_sent"
FOLLOW_UP_ACTION = "follow_up"
CONFIRMATION_TRIGGER = "quotation_accepted"
CONFIRMATION_ACTION = "confirm_order"
# The Quotation revision task follows a declined quotation and a revision Sales starts on their own alike.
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
# A rejected payment leaves the order's salesperson to follow up with the customer until a new payment is recorded.
PAYMENT_FOLLOW_UP_TRIGGER = "payment_rejected"
PAYMENT_FOLLOW_UP_ACTION = "record_payment"
# Completing the testing of an order on credit leaves the accountant to draft its final invoice.
FINAL_INVOICE_TRIGGER = "credit_order_tested"
FINAL_INVOICE_ACTION = "invoice"
DUPLICATE_REVIEW_TRIGGER = "customer_duplicate_flagged"
DUPLICATE_REVIEW_ACTION = "review_duplicate"
