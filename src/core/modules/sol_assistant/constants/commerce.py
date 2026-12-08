"""The E-commerce documents the assistant reads and changes, named by their models since the assistant does not depend
on E-commerce."""

MODULE_COMMERCE = "sol_commerce"

MODEL_ORDER = "sale.order"
MODEL_ORDER_LINE = "sale.order.line"
MODEL_ORDER_DISCOUNT = "sale.order.discount"
MODEL_ORDER_TEMPLATE = "medilab.order.template"
MODEL_ORDER_TEMPLATE_SAVE = "medilab.order.template.save"
MODEL_QUOTATION = "medilab.quotation"
MODEL_QUOTATION_SEND = "medilab.quotation.send"
MODEL_COLLECTION_START = "medilab.sample.collection.start"
MODEL_CANCELLATION_REQUEST = "medilab.cancellation.request"
MODEL_SUPPORT_REQUEST = "medilab.support.request"
MODEL_PAYMENT_REQUEST = "medilab.payment.request"
MODEL_PAYMENT_REJECT = "medilab.payment.reject"
MODEL_PAYMENT = "account.payment"
MODEL_INVOICE = "account.move"
MODEL_PRODUCT = "product.template"

# An order's statuses and where its latest quotation stands, as the order keeps them.
ORDER_STATUSES = ("draft", "submitted", "claimed", "confirmed", "completed", "cancelled")
FINISHED_ORDER_STATUSES = ("completed", "cancelled")
# The status of a priority review the Lab Head has not decided yet.
REVIEW_WAITING = "pending"
QUOTATION_FOLLOW_UPS = ("unpaid", "paid", "accepted", "declined", "expired", "revising")
QUOTATION_STATUSES = ("sent", "accepted", "declined", "expired", "replaced")
# How a customer pays, how much in advance and when the balance is due, as the Send quotation dialog asks.
PAYMENT_METHODS = ("online", "bank_transfer", "cash")
ADVANCE_MODES = ("none", "full", "percentage", "fixed")
BALANCE_DUE = ("at_collection", "before_report")
# The accountant's group, whose members confirm and reject payments, and the administrator's.
BILLING_GROUPS = ("account.group_account_invoice", "base.group_system")
# How Sales receives a payment it records; online payments come from PayOS.
RECORDED_METHODS = ("bank_transfer", "cash")
# How the samples of an order reach the laboratory.
COLLECTION_PICKUP = "pickup"
COLLECTION_DROP_OFF = "drop_off"
# Where the samples are collected, as the assistant names it, and the order's way they reach the laboratory.
COLLECTION_PLACES = {"customer_site": COLLECTION_PICKUP, "laboratory": COLLECTION_DROP_OFF}
# The part of the day the customer prefers for the pickup or the drop-off.
COLLECTION_TIMES = ("morning", "afternoon", "any")
# The periods an order list is narrowed to, and the date it is narrowed by.
PERIODS = ("today", "this_week", "this_month")
PERIOD_DATES = {"created": "create_date", "confirmed": "confirmed_at"}
# How many records of each kind of waiting work are listed.
WAITING_LIMIT = 10
# How many confirmed orders of the person are looked at for a sample collection still to start.
COLLECTION_POOL = 200
# The contexts the order form's Send quotation and Start sample collection buttons set to check the order before their
# dialogs open.
QUOTATION_DIALOG = "medilab_quotation_dialog"
COLLECTION_DIALOG = "medilab_collection_dialog"
