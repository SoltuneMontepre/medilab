"""Names of the portal home's counters and of the Dispatches page's views beside the statuses."""

DISPATCH_COUNTER = "dispatch_count"
# The received dispatches with tests still waiting for a result.
PORTAL_VIEW_DUE = "due"
# The dispatches awaiting receipt or with results due, past the date the results are expected.
PORTAL_VIEW_OVERDUE = "overdue"
# The views the portal home's figures open, in the order the Dispatches page offers them.
PORTAL_VIEWS = (PORTAL_VIEW_DUE, PORTAL_VIEW_OVERDUE)
