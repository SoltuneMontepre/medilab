"""Statuses of a sale order, of a cancellation request and of a quotation."""

SOURCE_PORTAL = "portal"
SOURCE_SALES = "sales"

STATUS_DRAFT = "draft"
STATUS_SUBMITTED = "submitted"
STATUS_CLAIMED = "claimed"
STATUS_CONFIRMED = "confirmed"
STATUS_COMPLETED = "completed"
STATUS_CANCELLED = "cancelled"
# The statuses the customer sees that are not order statuses.
STATUS_QUOTED = "quoted"
STATUS_PROCESSING = "processing"
STATUS_WAITING = "waiting"
STATUS_TESTING = "testing"

CUSTOMER_CANCELLABLE = (STATUS_DRAFT, STATUS_SUBMITTED, STATUS_CLAIMED)
PORTAL_ORDERS_PER_PAGE = 20
# How many catalog items an order history row names before it counts the rest.
PORTAL_SUMMARY_ITEMS = 3
FINISHED_STATUSES = (STATUS_COMPLETED, STATUS_CANCELLED)
NOTIFIED_STATUSES = (STATUS_SUBMITTED, STATUS_CLAIMED, STATUS_CANCELLED)
# The statuses from which the order's content changes only through a revised quotation the customer accepts.
FROZEN_STATUSES = (STATUS_CONFIRMED, STATUS_COMPLETED)

CANCELLATION_TRIGGER = "order_cancellation_requested"
CANCELLATION_ACTION = "decide"
REQUESTED = "requested"
ACCEPTED = "accepted"
DECLINED = "declined"
WITHDRAWN = "withdrawn"

QUOTATION_SENT = "sent"
QUOTATION_ACCEPTED = "accepted"
QUOTATION_DECLINED = "declined"
QUOTATION_EXPIRED = "expired"
QUOTATION_REPLACED = "replaced"

ADVANCE_NONE = "none"
ADVANCE_FULL = "full"
ADVANCE_PERCENTAGE = "percentage"
ADVANCE_FIXED = "fixed"
ADVANCE_PAID_STATES = ("paid", "in_payment")
# When the balance after the advance is due; whatever Sales chose, the issued report waits until the order is paid.
BALANCE_BEFORE_COLLECTION = "before_collection"
BALANCE_AT_COLLECTION = "at_collection"
BALANCE_BEFORE_REPORT = "before_report"
# The advance fields stop changing once the current revision is sent.
ADVANCE_FIELDS = frozenset({"advance_method", "payment_method", "advance_mode", "advance_value", "balance_due"})
# The quotation statuses under which the order's advance, lines and samples stay as quoted.
QUOTATION_FROZEN_STATUSES = (QUOTATION_SENT, QUOTATION_ACCEPTED)

FOLLOW_UP_UNPAID = "unpaid"
FOLLOW_UP_PAID = "paid"
FOLLOW_UP_BY_QUOTATION_STATUS = {
    QUOTATION_SENT: FOLLOW_UP_UNPAID,
    QUOTATION_ACCEPTED: FOLLOW_UP_PAID,
    QUOTATION_DECLINED: QUOTATION_DECLINED,
    QUOTATION_EXPIRED: QUOTATION_EXPIRED,
}

# What the customer and sales agreed on the order itself, and the test request made from it: they stop changing once
# the order is confirmed.
FROZEN_ORDER_FIELDS = frozenset({"customer_id", "partner_id", "payment_deadline", "validity_date", "test_request_id"})
# The line fields that stop changing once the quotation is sent or the order is confirmed; a line that became a down
# payment or a package part would no longer count as content.
FROZEN_LINE_FIELDS = frozenset(
    {
        "product_id",
        "product_uom_qty",
        "product_uom_id",
        "price_unit",
        "discount",
        "tax_ids",
        "sample_id",
        "sample_type_id",
        "parameter_method_id",
        "is_downpayment",
        "linked_line_id",
        "order_id",
    }
)

# The dates and priority of the order that stop changing once the quotation is sent.
DATE_FIELDS = frozenset({"requested_date", "committed_date", "priority_request"})

# How and when the samples reach the laboratory, which Sales changes until sample collection starts.
COLLECTION_FIELDS = frozenset(
    {"collection_method", "collection_address", "collection_time", "collection_note", "expected_collection_date"}
)

# The sample fields that stop changing with the lines.
FROZEN_SAMPLE_FIELDS = frozenset(
    {"order_id", "customer_sample_name", "sample_type_id", "physical_state", "regulation_id", "sequence"}
)

PORTAL_LOCKED_ORDER_FIELDS = frozenset(
    {
        "accepted_at",
        "advance_method",
        "advance_mode",
        "advance_value",
        "balance_due",
        "claimed_at",
        "confirmed_at",
        "customer_id",
        "committed_date",
        "order_status",
        "priority_request",
        "requested_date",
        "turnaround_days",
        "payment_deadline",
        "reordered_from_id",
        "reorder_note",
        "source",
        "submitted_at",
        "test_request_id",
        "user_id",
    }
)
PORTAL_LOCKED_LINE_FIELDS = frozenset(
    {
        "discount",
        "manual_price",
        "price_subtotal",
        "price_tax",
        "price_total",
        "price_unit",
        "purchase_price",
        "tax_ids",
        "technical_price_unit",
    }
)

# How the customer wants the samples to reach the laboratory.
COLLECTION_PICKUP = "pickup"
COLLECTION_DROP_OFF = "drop_off"
COLLECTION_METHODS = [
    (COLLECTION_DROP_OFF, "At the laboratory"),
    (COLLECTION_PICKUP, "At the customer's address"),
]
# The part of the day the customer prefers for the pickup or the drop-off.
COLLECTION_TIMES = [("morning", "Morning"), ("afternoon", "Afternoon"), ("any", "Any time")]
# Days ahead of today the customer can choose for the pickup or the drop-off.
COLLECTION_DAYS = 31
