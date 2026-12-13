"""In-process synchronization markers; JSON-RPC context values cannot impersonate them."""

CALENDAR_SYNC_CONTEXT = "medilab_skip_calendar_sync"
CALENDAR_SYNC_TOKEN = object()
# The scheduler has already checked the slot before writing its times.
SCHEDULING_CONTEXT = "medilab_scheduling"
SCHEDULING_TOKEN = object()
# The caller plans the department once its testing tasks are all created.
PLAN_DEFERRED_CONTEXT = "medilab_plan_deferred"
PLAN_DEFERRED_TOKEN = object()
# A machine's create or write replans once its links and services are saved, not once for each of them.
REPLAN_DEFERRED_CONTEXT = "medilab_replan_deferred"
REPLAN_DEFERRED_TOKEN = object()
