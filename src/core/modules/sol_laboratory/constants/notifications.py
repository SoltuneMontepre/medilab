"""Channels and event codes of notifications."""

CHANNEL_POPUP = "popup"
CHANNEL_EMAIL = "email"
CHANNEL_PUSH = "push"
CHANNELS = (CHANNEL_POPUP, CHANNEL_EMAIL, CHANNEL_PUSH)
# The bus message by which Odoo's web client adds a message to the inbox, counts it and pops it up.
INBOX_BUS_NOTIFICATION = "mail.message/notification"
# Odoo's job that sends the queued pushes to browsers.
WEB_PUSH_CRON = "mail.ir_cron_web_push_notification"
EVENT_TASK_REMINDER = "task.reminder"
EVENT_LOCATION_BOOKING_REMINDER = "location_booking.reminder"
EVENT_SAMPLE_INSUFFICIENT = "sample.insufficient"
EVENT_HANDOVER_RECORD_SIGNED = "handover_record.signed"
EVENT_TEST_RESULT_REJECTED = "test_result.rejected"
EVENT_TEST_RESULT_SENT = "test_result.sent"
EVENT_TEST_REPORT_ISSUED = "test_report.issued"
EVENT_TEST_REPORT_DELIVERED = "test_report.delivered"
EVENT_TEST_REPORT_TO_DELIVER = "test_report.to_deliver"
EVENT_TEST_REPORT_PICKUP = "test_report.pickup"
EVENT_TEST_REPORT_PICKUP_EXPECTED = "test_report.pickup_expected"
EVENT_TEST_REPORT_TO_POST = "test_report.to_post"
EVENT_TEST_REQUEST_COUNTER_RECEPTION = "test_request.counter_reception"
EVENT_CHANGE_REQUEST_APPROVED = "change_request.approved"
EVENT_CHANGE_REQUEST_REJECTED = "change_request.rejected"
EVENT_DOCUMENT_LOCK_RELEASED = "document_lock.released"
EVENT_SIGNING_CERTIFICATE_ALERT = "signing_certificate.alert"
EVENT_QUALITY_REGISTRATION_EXPIRY = "quality_registration.expiry"
EVENT_LABORATORY_FILE_VERSION_REJECTED = "laboratory_file_version.rejected"
EVENT_SAMPLE_TEST_AT_RISK = "sample_test.at_risk"
EVENT_MACHINE_BOOKING_OVERRUN = "machine_booking.overrun"
EVENT_MACHINE_BOOKING_MISSED = "machine_booking.missed"
EVENT_MACHINE_BOOKING_RETURNED = "machine_booking.returned"
EVENT_MACHINE_BOOKING_PREEMPTED = "machine_booking.preempted"
EVENT_MACHINE_BOOKING_APPROVED = "machine_booking.approved"
EVENT_MACHINE_BOOKING_PROPOSED = "machine_booking.proposed"
EVENT_MACHINE_BOOKING_MOVE_DECIDED = "machine_booking.move_decided"
EVENT_PLAN_REVISION_PUSH_BACK = "plan_revision.push_back"
EVENT_MACHINE_BOOKING_MOVED = "machine_booking.moved"
EVENT_MACHINE_BOOKING_PROPOSAL_MOVED = "machine_booking.proposal_moved"
EVENT_TASK_ASSIGNED = "task.assigned"
EVENT_TASK_ROLE_UNSTAFFED = "task.role_unstaffed"
EVENT_TASK_QUEUED = "task.queued"
EVENT_TEST_RESULT_INTERRUPTED = "test_result.interrupted"
EVENT_MESSAGE_MENTION = "message.mention"
EVENT_DISPATCH_RECEIVED = "subcontract_dispatch.received"
EVENT_DISPATCH_DELIVERY_FAILED = "subcontract_dispatch.delivery_failed"
EVENT_DISPATCH_SENT = "subcontract_dispatch.sent"
EVENT_DISPATCH_TEST_CANCELLED = "subcontract_dispatch.test_cancelled"
EVENT_DISPATCH_OVERDUE = "subcontract_dispatch.overdue"
# The events that reach a subcontractor's people, in the order their preferences list them.
SUBCONTRACTOR_EVENTS = (
    EVENT_DISPATCH_SENT,
    EVENT_DISPATCH_TEST_CANCELLED,
    EVENT_DISPATCH_OVERDUE,
    EVENT_TEST_RESULT_REJECTED,
)
# Brevo's create-webhook auth.type bearer. The token is compared, never stored.
BREVO_WEBHOOK_TOKEN = "BREVO_WEBHOOK_TOKEN"
BREVO_SMTP_HOST = "BREVO_SMTP_HOST"
BREVO_SMTP_PORT = "BREVO_SMTP_PORT"
BREVO_SMTP_USER = "BREVO_SMTP_USER"
BREVO_SMTP_PASSWORD = "BREVO_SMTP_PASSWORD"
# Comma-separated addresses and @domain entries. When set, an email with any other recipient is not relayed through Brevo.
BREVO_ALLOWED_RECIPIENTS = "BREVO_ALLOWED_RECIPIENTS"
# The header Brevo returns in its webhook events, naming the notification an email was sent for.
BREVO_CUSTOM_HEADER = "X-Mailin-custom"
BREVO_NOTIFICATION_TAG = "notification:"
FIREBASE_PROJECT_ID = "FIREBASE_PROJECT_ID"
FIREBASE_CREDENTIALS = "FIREBASE_CREDENTIALS"
# The job that pushes notifications to Medilab Mobile.
PUSH_JOB = "notifications.push"
# Seconds a pass of the push cron spends before it leaves the remaining pushes to the next pass, so a slow push
# service never holds the one cron worker near its time limit.
PUSH_PASS_SECONDS = 300
VIETNAM_ZONE = "Asia/Ho_Chi_Minh"
