"""System parameters of the Laboratory module and their defaults."""

SAFETY_MARGIN_PARAMETER = "sol_laboratory.safety_margin_days"
DEFAULT_SAFETY_MARGIN_DAYS = 1
REMINDER_LEAD_PARAMETER = "sol_laboratory.reminder_lead_minutes"
DEFAULT_REMINDER_LEAD_MINUTES = 15
MANDATORY_EMAIL_RETRY_COUNT_PARAMETER = "sol_laboratory.mandatory_email_retry_count"
DEFAULT_MANDATORY_EMAIL_RETRY_COUNT = 3
MANDATORY_EMAIL_RETRY_INTERVAL_HOURS_PARAMETER = "sol_laboratory.mandatory_email_retry_interval_hours"
DEFAULT_MANDATORY_EMAIL_RETRY_INTERVAL_HOURS = 1
# No default: entries are kept for ever until a retention period is set.
AUDIT_RETENTION_PARAMETER = "sol_laboratory.audit_retention_days"
SAMPLE_RETENTION_REMINDER_PARAMETER = "sol_laboratory.sample_retention_reminder_days"
DEFAULT_SAMPLE_RETENTION_REMINDER_DAYS = 7
URGENCY_HOURS_PARAMETER = "sol_laboratory.urgency_hours"
# No default: nobody carries dispatches until the administrator names the role.
SAMPLE_DELIVERY_ROLE_PARAMETER = "sol_laboratory.sample_delivery_role_id"
DEFAULT_URGENCY_HOURS = 24
COLLECTION_TRAVEL_PARAMETER = "sol_laboratory.collection_travel_minutes"
DEFAULT_COLLECTION_TRAVEL_MINUTES = 60
# Days an issued report may wait for its delivery before it is flagged late.
REPORT_DELIVERY_LATE_PARAMETER = "sol_laboratory.report_delivery_late_days"
DEFAULT_REPORT_DELIVERY_LATE_DAYS = 3
# Hours before an in-person pickup appointment when the customer and the laboratory are reminded.
PICKUP_REMINDER_HOURS = 24
CALIBRATION_WARNING_PARAMETER = "sol_laboratory.calibration_warning_days"
MAINTENANCE_WARNING_PARAMETER = "sol_laboratory.maintenance_warning_days"
REPAIR_WARNING_PARAMETER = "sol_laboratory.repair_warning_days"
DEFAULT_MACHINE_WARNING_DAYS = 7
DIGITAL_SIGNING_PARAMETER = "sol_laboratory.digital_signing_enabled"
SIGNING_CERTIFICATE_ALERT_PARAMETER = "sol_laboratory.signing_certificate_alert_days"
DEFAULT_SIGNING_CERTIFICATE_ALERT_DAYS = 30
SIGNING_CONFIRMATION_PARAMETER = "sol_laboratory.signing_confirmation_minutes"
DEFAULT_SIGNING_CONFIRMATION_MINUTES = 10
SIGNING_CONFIRMATION_LIMITS = (1, 60)
QUALITY_REGISTRATION_WARNING_PARAMETER = "sol_laboratory.quality_registration_warning_days"
DEFAULT_QUALITY_REGISTRATION_WARNING_DAYS = 30
# Set once by the migration that adds the portal columns: the portal shows the mandatory notices written after it by code
# that does not know the columns. Nothing is shown from this rule when it is missing.
NOTICE_PORTAL_SINCE_PARAMETER = "sol_laboratory.notice_portal_since"
LOCK_TIMEOUT_PARAMETER = "sol_laboratory.lock_timeout_minutes"
DEFAULT_LOCK_TIMEOUT_MINUTES = 15
JOB_RETENTION_PARAMETER = "sol_laboratory.job_retention_days"
LOCK_RETENTION_PARAMETER = "sol_laboratory.lock_retention_days"
NOTIFICATION_RETENTION_PARAMETER = "sol_laboratory.notification_retention_days"
DEVICE_RETENTION_PARAMETER = "sol_laboratory.device_retention_days"
# Days the cleanup job keeps finished job items and runs, ended locks, read notifications and turned-off devices.
DEFAULT_RETENTION_DAYS = 90
LABORATORY_FOLDER_RETENTION_PARAMETER = "sol_laboratory.laboratory_folder_retention_days"
# Five years, assumed until the laboratory gives a period: no document sets how long laboratory files are kept.
DEFAULT_LABORATORY_FOLDER_RETENTION_DAYS = 1825
LABORATORY_FILE_LOCK_PARAMETER = "sol_laboratory.laboratory_file_lock_minutes"
DEFAULT_LABORATORY_FILE_LOCK_MINUTES = 30
LABORATORY_FILE_URL_PARAMETER = "sol_laboratory.laboratory_file_url_minutes"
DEFAULT_LABORATORY_FILE_URL_MINUTES = 15
# Seven days, the longest a presigned address of the bucket lasts.
LONGEST_LABORATORY_FILE_URL_MINUTES = 7 * 24 * 60
LABORATORY_UPLOAD_PARAMETER = "sol_laboratory.laboratory_upload_hours"
DEFAULT_LABORATORY_UPLOAD_HOURS = 24
# An unfinished upload expires before the bucket's lifecycle rule aborts its parts, after 7 days.
LIFECYCLE_ABORT_HOURS = 7 * 24
LABORATORY_EDITING_IDLE_PARAMETER = "sol_laboratory.laboratory_editing_idle_hours"
DEFAULT_LABORATORY_EDITING_IDLE_HOURS = 12
RESULT_CHECK_MINIMUM_PARAMETER = "sol_laboratory.result_check_minimum_count"
DEFAULT_RESULT_CHECK_MINIMUM = 10
RESULT_CHECK_DEVIATIONS_PARAMETER = "sol_laboratory.result_check_deviations"
DEFAULT_RESULT_CHECK_DEVIATIONS = 3.0
RESULT_CHECK_MARGIN_PARAMETER = "sol_laboratory.result_check_limit_margin_percent"
DEFAULT_RESULT_CHECK_MARGIN = 10.0
MOBILE_MINIMUM_VERSION_PARAMETER = "sol_laboratory.mobile_minimum_version"
MOBILE_STOPPED_VERSIONS_PARAMETER = "sol_laboratory.mobile_stopped_versions"
