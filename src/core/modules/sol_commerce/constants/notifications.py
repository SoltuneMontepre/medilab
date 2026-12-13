EVENT_INVOICE_SENT = "invoice.sent"
EVENT_INVOICE_OVERDUE = "invoice.overdue"
EVENT_PAYMENT_RECEIPT = "payment.receipt"
EVENT_PAYMENT_REJECTED = "payment.rejected"
EVENT_ORDER_UPDATED = "order.updated"
EVENT_BALANCE_REQUESTED = "payment.balance_requested"
EVENT_QUOTATION_SENT = "quotation.sent"
EVENT_QUOTATION_APPROVAL_REQUESTED = "quotation.approval_requested"
EVENT_RESULT_RELEASED = "result.released"
EVENT_COLLECTION_FAILED = "collection.failed"
# The events whose email asks the customer to pay.
PAYMENT_EVENTS = frozenset({EVENT_QUOTATION_SENT, EVENT_BALANCE_REQUESTED, EVENT_INVOICE_SENT, EVENT_INVOICE_OVERDUE})
