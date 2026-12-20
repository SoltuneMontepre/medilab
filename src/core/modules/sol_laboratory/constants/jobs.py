"""Context keys of scheduled jobs and what the cleanup job removes."""

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DOCUMENT_LOCK,
    MODEL_JOB_ITEM,
    MODEL_JOB_RUN,
    MODEL_LABORATORY_FILE_LOCK,
    MODEL_MAIL_NOTIFICATION,
    MODEL_MOBILE_DEVICE,
)

# Context key holding the id of the job run a job's work is done in.
JOB_RUN_CONTEXT = "medilab_job_run_id"
# Context key with which the cleanup job removes archived audit entries; it takes effect only with full rights.
CLEANUP_CONTEXT = "medilab_cleanup"
# Key of the cleanup job.
CLEANUP_JOB = "cleanup"
# Key of the job that warns administrators before a registration, designation or other legal record expires.
CERTIFICATE_EXPIRY_JOB = "certificate.expiry"
# Key of the job that sends each tester and head of department a daily summary of their sample tests at risk.
AT_RISK_SUMMARY_JOB = "sample_tests.at_risk_summary"
# Key of the job that removes the roles given until a date once that date ends.
ROLE_GRANTS_EXPIRE_JOB = "role_grants.expire"
# Key of the job that notifies the bookings whose end passed while they still hold their machine.
MACHINE_BOOKINGS_OVERRUN_JOB = "machine_bookings.overrun"
# Key of the job that notifies the bookings whose start passed without the tester starting them.
MACHINE_BOOKINGS_MISSED_JOB = "machine_bookings.missed"
# Key of the job that proposes the plan revisions combining a department's runs.
MACHINE_BOOKINGS_COMBINE_RUNS_JOB = "machine_bookings.combine_runs"

# Key of the job that tells subcontractors once about each dispatch whose results are overdue.
DISPATCHES_OVERDUE_JOB = "subcontract_dispatches.overdue"

# Key of the job that prepares the PDF of each report waiting for its lab head.
TEST_REPORT_PREPARE_JOB = "test_report.prepare"
# Key of the job that reminds the customer and the laboratory before an in-person pickup appointment.
TEST_REPORT_PICKUP_REMINDER_JOB = "test_report.pickup_reminder"
# What the cleanup job removes: each kind, its model and the settings field holding its retention period in days.
CLEANUP_KINDS = {
    "job_items": (MODEL_JOB_ITEM, "job_retention_days"),
    "job_runs": (MODEL_JOB_RUN, "job_retention_days"),
    "locks": (MODEL_DOCUMENT_LOCK, "lock_retention_days"),
    "notifications": (MODEL_MAIL_NOTIFICATION, "notification_retention_days"),
    "devices": (MODEL_MOBILE_DEVICE, "device_retention_days"),
    "laboratory_file_locks": (MODEL_LABORATORY_FILE_LOCK, "lock_retention_days"),
}
# Kind of the archive files the cleanup job writes of audit entries.
AUDIT_KIND = "audit_entry"
# Settings fields of the retention periods of what the cleanup job removes.
CLEANUP_RETENTION_FIELDS = tuple(dict.fromkeys(retention for _model, retention in CLEANUP_KINDS.values()))
