"""Names of the portal home's counters and of the Dispatches page's views beside the statuses, and the addresses of the
portal pages that notices open."""

DISPATCH_COUNTER = "dispatch_count"
# The received dispatches with tests still waiting for a result.
PORTAL_VIEW_DUE = "due"
# The dispatches awaiting receipt or with results due, past the date the results are expected.
PORTAL_VIEW_OVERDUE = "overdue"
# The views the portal home's figures open, in the order the Dispatches page offers them.
PORTAL_VIEWS = (PORTAL_VIEW_DUE, PORTAL_VIEW_OVERDUE)
# The subcontractor's list of dispatches; a dispatch's page is below it.
DISPATCHES_PAGE = "/my/dispatches"
# The customer's list of test reports.
TEST_REPORTS_PAGE = "/my/test-reports"
# The list of the portal user's notices; a notice's page is below it.
NOTIFICATIONS_PAGE = "/my/notifications"
# The portal user's language, security links and notification preferences.
SETTINGS_PAGE = "/my/settings"
