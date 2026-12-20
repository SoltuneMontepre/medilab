import os
from datetime import datetime, timedelta
from unittest.mock import patch

import requests
from google.auth.exceptions import TransportError

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .mobile_phones import push_token
from odoo.addons.sol_laboratory.constants.jobs import JOB_RUN_CONTEXT
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS
from odoo.addons.sol_laboratory.constants.notifications import (
    BREVO_CUSTOM_HEADER,
    BREVO_NOTIFICATION_TAG,
    BREVO_SMTP_HOST,
    BREVO_SMTP_PASSWORD,
    BREVO_SMTP_PORT,
    BREVO_SMTP_USER,
    BREVO_WEBHOOK_TOKEN,
    CHANNEL_EMAIL,
    EVENT_TASK_REMINDER,
    EVENT_TEST_REPORT_ISSUED,
    FIREBASE_CREDENTIALS,
    FIREBASE_PROJECT_ID,
    PUSH_JOB,
    PUSH_PASS_SECONDS,
)
from odoo.addons.sol_laboratory.models.system.scheduled_job import CRON_PASS_KEY, CRON_PROGRESS_KEY, PermanentJobError
from odoo.addons.sol_laboratory.services import firebase_client
from odoo.addons.sol_laboratory.services.firebase_client import (
    FirebaseClient,
    PermanentTokenError,
    TemporaryFirebaseError,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.english_visitor import EnglishVisitor


class _Response:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _JsonError(_Response):
    def json(self):
        raise ValueError("not json")


class _Credentials:
    def __init__(self, valid=True):
        self.valid = valid
        self.token = "access-token"
        self.refreshed = False

    def refresh(self, request):
        self.refreshed = True
        self.valid = True


@tagged("post_install", "-at_install")
class TestNotifications(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env["res.users"].create(
            {
                "name": "Notifier",
                "login": "notifier",
                "email": "notifier@example.com",
                "notification_type": "inbox",
                "group_ids": [(6, 0, cls.env.ref("base.group_user").ids)],
            }
        )
        cls.user.partner_id.email = "notifier@example.com"
        cls.event = cls.env["mail.message.subtype"]._event(EVENT_TASK_REMINDER)
        cls.task_type = cls.env["medilab.task.type"].search([], limit=1)

    def test_the_same_key_returns_one_message(self):
        task = self._task()
        first = self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "once", "Body", partners=self.user.partner_id
        )
        second = self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "once", "Body", partners=self.user.partner_id
        )
        self.assertEqual(first, second)
        mine = first.notification_ids.filtered(lambda item: item.res_partner_id == self.user.partner_id)
        self.assertEqual(len(mine), 1)

    def test_a_notice_the_system_writes_is_kept_in_every_language(self):
        self.env["res.lang"]._activate_lang("vi_VN")
        self.user.lang = "en_US"
        words = {"en_US": ("Reminder", "Weigh the sample"), "vi_VN": ("Nhắc việc", "Cân mẫu")}

        message = self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER,
            self._task(),
            "every-language",
            lambda env: words[env.lang][1],
            subject=lambda env: words[env.lang][0],
            partners=self.user.partner_id,
        )

        self.assertEqual(message.subject, "Reminder")
        self.assertIn("Weigh the sample", assert_instance(message.body, str))
        vietnamese = message.with_context(lang="vi_VN")
        self.assertEqual((vietnamese.reader_subject, vietnamese.reader_body), ("Nhắc việc", "<p>Cân mẫu</p>"))
        self.assertEqual(message.with_context(lang="en_US").reader_subject, "Reminder")

    def test_a_mandatory_channel_cannot_be_turned_off(self):
        event = self.env["mail.message.subtype"]._event(EVENT_TEST_REPORT_ISSUED)
        with self.assertRaises(UserError):
            self.env["medilab.notification.preference"].with_user(self.user).set_own(event, CHANNEL_EMAIL, False)

    def test_turning_email_off_skips_that_channel(self):
        self.env["medilab.notification.preference"].with_user(self.user).set_own(self.event, CHANNEL_EMAIL, False)
        task = self._task()
        message = self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "email-off", "Body", partners=self.user.partner_id
        )
        mine = message.notification_ids.filtered(lambda item: item.res_partner_id == self.user.partner_id)
        self.assertFalse(mine.mail_mail_id)

    def test_a_missing_email_is_logged_and_not_queued(self):
        partner = self.env["res.partner"].create({"name": "No email"})
        task = self._task()
        with self.assertLogs("odoo.addons.sol_laboratory.models.notifications.mail_message", level="WARNING") as logged:
            message = self.env["mail.message"].raise_event(
                EVENT_TASK_REMINDER, task, "no-email", "Body", partners=partner
            )
        self.assertFalse(message.notification_ids.filtered(lambda item: item.res_partner_id == partner).mail_mail_id)
        self.assertTrue(logged.output)

    def test_a_reminder_is_sent_once(self):
        person = self.env["medilab.person"].create({"name": "Assignee", "login": "assignee.reminder"})
        start = fields.Datetime.now() + timedelta(minutes=10)
        task = self.env["medilab.task"].create(
            {
                "type_id": self.task_type.id,
                "name": "Start soon",
                "assignee_id": person.id,
                "planned_start": start,
            }
        )
        event = self.env["calendar.event"].search([("medilab_task_id", "=", task.id)])
        self.assertTrue(event)
        self.assertFalse(event.alarm_ids)
        self.env["medilab.scheduled.job"]._run_key("notifications.remind")
        self.env["medilab.scheduled.job"]._run_key("notifications.remind")
        messages = self.env["mail.message"].search([("notification_key", "like", f"calendar:{event.id}:reminder:%")])
        self.assertEqual(len(messages), 1)

    def test_an_email_outage_leaves_one_mail_and_a_later_run_sends_it(self):
        self.user.notification_type = "email"
        task = self._task()
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "smtp-down", "Body", partners=self.user.partner_id
        )
        mail = self.env["mail.mail"].search([("email_to", "=", self.user.email)], order="id desc", limit=1)
        item = self.env["medilab.job.item"].search([("item_key", "=", f"mail:{mail.id}")], limit=1)
        job = item.job_id

        def down(self, auto_commit=False, raise_exception=False, post_send_callback=None):
            raise ConnectionError("smtp down")

        with patch("odoo.addons.mail.models.mail_mail.MailMail.send", down), self.assertRaises(ConnectionError):
            job._handle_notifications_email(item)
        self.assertEqual(mail.state, "outgoing")
        job._handle_notifications_email(item)
        self.assertNotEqual(mail.state, "exception")
        self.assertEqual(self.env["medilab.job.item"].search_count([("item_key", "=", f"mail:{mail.id}")]), 1)

    def test_a_mandatory_email_retries_temporary_failures_then_marks_a_bounce(self):
        self.user.notification_type = "email"
        task = self._task()
        message = self.env["mail.message"].raise_event(
            EVENT_TEST_REPORT_ISSUED, task, "mandatory-email-retries", "Body", partners=self.user.partner_id
        )
        notification = message.notification_ids.filtered(lambda item: item.res_partner_id == self.user.partner_id)
        mail = notification.mail_mail_id
        item = self.env["medilab.job.item"].search([("item_key", "=", f"mail:{mail.id}")], limit=1)
        settings = self.env[MODEL_RES_CONFIG_SETTINGS]
        retry_count = settings._get_parameter("mandatory_email_retry_count")
        retry_hours = settings._get_parameter("mandatory_email_retry_interval_hours")

        def temporary_failure(mail, **kwargs):
            mail.write({"state": "exception", "failure_type": "mail_smtp", "failure_reason": "SMTP unavailable"})

        with patch("odoo.addons.mail.models.mail_mail.MailMail.send", temporary_failure):
            for attempt in range(1, retry_count + 2):
                attempted_at = fields.Datetime.now()
                next_attempt = item.job_id._handle_notifications_email(item)
                self.assertEqual(notification.email_retry_attempts, attempt)
                if attempt <= retry_count:
                    next_attempt = assert_instance(next_attempt, datetime)
                    expected = attempted_at + timedelta(hours=retry_hours)
                    self.assertLessEqual(expected, next_attempt)
                    self.assertLessEqual(next_attempt, expected + timedelta(seconds=1))
                else:
                    self.assertIsNone(next_attempt)

        self.assertTrue(self.user.partner_id.email_bounced)
        self.assertEqual(notification.notification_status, "bounce")

    def test_a_failed_email_leaves_the_inbox_notice_delivered(self):
        message = self.env["mail.message"].raise_event(
            EVENT_TEST_REPORT_ISSUED, self._task(), "inbox-email-fails", "Body", partners=self.user.partner_id
        )
        notification = message.notification_ids.filtered(lambda item: item.res_partner_id == self.user.partner_id)
        self.assertEqual(notification.notification_type, "inbox")
        item = self.env["medilab.job.item"].search([("item_key", "=", f"mail:{notification.mail_mail_id.id}")], limit=1)
        retry_count = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("mandatory_email_retry_count")

        def temporary_failure(mail, **kwargs):
            mail.write({"state": "exception", "failure_type": "mail_smtp", "failure_reason": "SMTP unavailable"})

        with patch("odoo.addons.mail.models.mail_mail.MailMail.send", temporary_failure):
            for _attempt in range(retry_count + 1):
                item.job_id._handle_notifications_email(item)
        notification._apply_brevo_event(
            {
                "event": "hard_bounce",
                "email": self.user.email,
                BREVO_CUSTOM_HEADER: f"{BREVO_NOTIFICATION_TAG}{notification.id}",
            }
        )

        self.assertTrue(self.user.partner_id.email_bounced)
        self.assertEqual(notification.notification_status, "sent")
        self.assertFalse(notification._filtered_for_web_client())

    def test_correcting_a_bounced_address_requires_confirmation(self):
        partner = self.env["res.partner"].create({"name": "Bounced customer", "email": "old@example.com"})
        partner.email_bounced = True

        with patch("secrets.token_urlsafe", return_value="confirmation-token"):
            partner.write({"email": "new@example.com"})

        self.assertEqual(partner.email, "new@example.com")
        self.assertTrue(partner.email_bounced)
        self.assertTrue(partner.email_confirmation_token)
        blocked_mail = self.env["mail.mail"].create(
            {
                "subject": "Automatic notice",
                "email_to": partner.email,
                "recipient_ids": [(4, partner.id)],
                "state": "outgoing",
            }
        )
        blocked_mail.send()
        self.assertEqual(blocked_mail.state, "cancel")
        raw_address_mail = self.env["mail.mail"].create(
            {"subject": "Raw automatic notice", "email_to": partner.email, "state": "outgoing"}
        )
        raw_address_mail.send()
        self.assertEqual(raw_address_mail.state, "cancel")
        self.assertTrue(partner._confirm_email_address("confirmation-token"))
        self.assertFalse(partner.email_bounced)
        self.assertFalse(partner.email_confirmation_token)
        self.assertFalse(partner._confirm_email_address("confirmation-token"))

    def test_a_rejected_token_turns_the_device_off_and_a_temporary_error_does_not(self):
        device = push_token(self.env, self.user, "token-1")
        self.env["medilab.notification.preference"].with_user(self.user).set_own(self.event, "push", True)
        task = self._task()
        self.env["mail.message"].raise_event(EVENT_TASK_REMINDER, task, "push-1", "Body", partners=self.user.partner_id)
        delivery = self.env["medilab.push.delivery"].search([("mobile_device_id", "=", device.id)])
        client = FirebaseClient(object(), "project")

        def permanent(token, title, body, data):
            raise PermanentTokenError("UNREGISTERED")

        with (
            patch(
                "odoo.addons.sol_laboratory.models.notifications.scheduled_job.firebase_client_from_env",
                return_value=client,
            ),
            patch.object(client, "send", permanent),
        ):
            self.env["medilab.scheduled.job"]._run_key("notifications.push")
        self.assertFalse(device.active)
        self.assertEqual(delivery.status, "skipped")

        device2 = push_token(self.env, self.user, "token-2", "ios")
        self.env["mail.message"].raise_event(EVENT_TASK_REMINDER, task, "push-2", "Body", partners=self.user.partner_id)
        delivery2 = self.env["medilab.push.delivery"].search([("mobile_device_id", "=", device2.id)])

        def temporary(token, title, body, data):
            raise TemporaryFirebaseError("503")

        with (
            patch(
                "odoo.addons.sol_laboratory.models.notifications.scheduled_job.firebase_client_from_env",
                return_value=client,
            ),
            patch.object(client, "send", temporary),
        ):
            self.env["medilab.scheduled.job"]._run_key("notifications.push")
        self.assertTrue(device2.active)
        self.assertEqual(delivery2.status, "pending")

    def test_firebase_classifies_permanent_and_temporary_errors(self):
        client = FirebaseClient(object(), "project")
        permanent = _Response(404, {"error": {"status": "UNREGISTERED", "details": [{"errorCode": "UNREGISTERED"}]}})
        temporary = _Response(503, {"error": {"status": "UNAVAILABLE"}})
        invalid = _Response(
            400,
            {
                "error": {
                    "status": "INVALID_ARGUMENT",
                    "message": "The registration token is not a valid FCM registration token",
                }
            },
        )
        with self.assertRaises(PermanentTokenError):
            client._raise_for_response(permanent)
        with self.assertRaises(TemporaryFirebaseError):
            client._raise_for_response(temporary)
        with self.assertRaises(PermanentTokenError):
            client._raise_for_response(invalid)
        with self.assertRaises(PermanentTokenError):
            client._raise_for_response(_Response(400, {"error": {"details": [{"errorCode": "SENDER_ID_MISMATCH"}]}}))
        with self.assertRaises(TemporaryFirebaseError):
            client._raise_for_response(_JsonError(500, None))
        with self.assertRaises(TemporaryFirebaseError):
            client._raise_for_response(_Response(400, ["not-an-object"]))
        with self.assertRaises(TemporaryFirebaseError):
            client._raise_for_response(_Response(400, {"error": "unavailable"}))
        with self.assertRaises(TemporaryFirebaseError):
            client._raise_for_response(_Response(429, {"error": {"status": "RESOURCE_EXHAUSTED"}}))
        with self.assertRaises(TemporaryFirebaseError):
            client._raise_for_response(
                _Response(400, {"error": {"status": "INVALID_ARGUMENT", "message": "A field is missing"}})
            )

    def test_send_refreshes_a_token_and_a_dropped_connection_can_be_retried(self):
        credentials = _Credentials(valid=False)
        client = FirebaseClient(credentials, "project")
        with patch(
            "odoo.addons.sol_laboratory.services.firebase_client.requests.post",
            return_value=_Response(200, {}),
        ):
            client.send("token", "Title", "Body", {})
        self.assertTrue(credentials.refreshed)
        ready = FirebaseClient(_Credentials(), "project")
        with (
            patch(
                "odoo.addons.sol_laboratory.services.firebase_client.requests.post",
                side_effect=requests.RequestException("down"),
            ),
            self.assertRaises(TemporaryFirebaseError),
        ):
            ready.send("token", "Title", "Body", {})

    def test_a_push_is_sent_with_high_priority_so_a_sleeping_phone_gets_it_at_once(self):
        client = FirebaseClient(_Credentials(), "project")
        with patch(
            "odoo.addons.sol_laboratory.services.firebase_client.requests.post",
            return_value=_Response(200, {}),
        ) as post:
            client.send("token", "Title", "Body", {})
        self.assertEqual(post.call_args.kwargs["json"]["message"]["android"], {"priority": "HIGH"})

    def test_a_token_refresh_waits_as_long_as_a_push_and_its_failure_can_be_retried(self):
        requests_made = []

        class _Refusing(_Credentials):
            def refresh(self, request):
                requests_made.append(request)
                raise TransportError("metadata server unreachable")

        client = FirebaseClient(_Refusing(valid=False), "project")
        with self.assertRaises(TemporaryFirebaseError):
            client.send("token", "Title", "Body", {})
        self.assertIsInstance(requests_made[0], firebase_client._TimedRequest)
        with patch.object(firebase_client.Request, "__call__", return_value="answer") as call:
            requests_made[0]("https://oauth2.googleapis.com/token", method="POST")
        self.assertEqual(call.call_args.kwargs["timeout"], firebase_client.TIMEOUT)

    def test_a_run_of_the_push_job_finds_the_firebase_credentials_once(self):
        push_token(self.env, self.user, "token-1")
        push_token(self.env, self.user, "token-2", "ios")
        self.env["medilab.notification.preference"].with_user(self.user).set_own(self.event, "push", True)
        task = self._task()
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "push-once", "Body", partners=self.user.partner_id
        )
        lookups = []

        def no_client():
            lookups.append(1)

        jobs = self.env["medilab.scheduled.job"]
        with patch("odoo.addons.sol_laboratory.models.notifications.scheduled_job.firebase_client_from_env", no_client):
            jobs._run_key(PUSH_JOB)
        deliveries = self.env["medilab.push.delivery"].search([("mobile_device_id.user_id", "=", self.user.id)])
        self.assertEqual(len(deliveries), 2)
        self.assertEqual(len(lookups), 1)
        self.assertEqual(set(deliveries.mapped("status")), {"pending"})
        log = assert_instance(jobs._by_key(PUSH_JOB).last_run_id.log, str)
        self.assertEqual(log.count("deferred"), 2)

    def test_a_pass_of_the_push_cron_that_spent_its_time_leaves_the_pushes_for_the_next(self):
        push_token(self.env, self.user, "token-1")
        self.env["medilab.notification.preference"].with_user(self.user).set_own(self.event, "push", True)
        task = self._task()
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "push-late", "Body", partners=self.user.partner_id
        )
        job = self.env["medilab.scheduled.job"]._by_key(PUSH_JOB)
        delivery = self.env["medilab.push.delivery"].search([("mobile_device_id.user_id", "=", self.user.id)])
        item = job.item_ids.filtered(lambda queued: queued.item_key == f"delivery:{delivery.id}")
        now = fields.Datetime.now()
        late = self.env["medilab.job.run"].create(
            {"job_id": job.id, "started_at": now - timedelta(seconds=PUSH_PASS_SECONDS + 1), "cron_pass": "late"}
        )
        fresh = self.env["medilab.job.run"].create({"job_id": job.id, "started_at": now, "cron_pass": "fresh"})

        def in_cron(run):
            return job.with_context(**{CRON_PROGRESS_KEY: 1, CRON_PASS_KEY: run.cron_pass, JOB_RUN_CONTEXT: run.id})

        self.assertTrue(in_cron(late)._push_pass_spent())
        self.assertFalse(in_cron(fresh)._push_pass_spent())
        self.assertFalse(job.with_context(**{JOB_RUN_CONTEXT: late.id})._push_pass_spent())
        with patch(
            "odoo.addons.sol_laboratory.models.notifications.scheduled_job.firebase_client_from_env",
            side_effect=AssertionError("A spent pass looks up no credentials."),
        ):
            deferred_to = assert_instance(in_cron(late)._handle_notifications_push(item), datetime)
        self.assertLessEqual(deferred_to, fields.Datetime.now())

    def client_from_env(self):
        client = firebase_client.firebase_client_from_env()
        if client is None:
            self.fail("No Firebase client was built.")
        return client

    def test_a_client_is_built_from_credentials_or_left_unset(self):
        credentials = _Credentials()
        with patch.dict(os.environ, {FIREBASE_PROJECT_ID: "project", FIREBASE_CREDENTIALS: "not-json"}):
            self.assertIsNone(firebase_client.firebase_client_from_env())
        with (
            patch.dict(os.environ, {FIREBASE_PROJECT_ID: "project", FIREBASE_CREDENTIALS: "{}"}),
            patch.object(
                firebase_client.service_account.Credentials,
                "from_service_account_info",
                return_value=credentials,
            ),
        ):
            client = self.client_from_env()
        self.assertEqual(client.project_id, "project")
        absent = {FIREBASE_PROJECT_ID: "", FIREBASE_CREDENTIALS: ""}
        with (
            patch.dict(os.environ, absent),
            patch("google.auth.default", side_effect=Exception("missing")),
        ):
            self.assertIsNone(firebase_client.firebase_client_from_env())
        with (
            patch.dict(os.environ, absent),
            patch("google.auth.default", return_value=(credentials, "detected")),
        ):
            detected = self.client_from_env()
        self.assertEqual(detected.project_id, "detected")
        with (
            patch.dict(os.environ, {FIREBASE_PROJECT_ID: "from-env", FIREBASE_CREDENTIALS: ""}),
            patch("google.auth.default", return_value=(credentials, None)),
        ):
            from_env = self.client_from_env()
        self.assertEqual(from_env.project_id, "from-env")
        with (
            patch.dict(os.environ, absent),
            patch("google.auth.default", return_value=(None, None)),
        ):
            self.assertIsNone(firebase_client.firebase_client_from_env())

    def test_moving_or_deleting_the_event_updates_the_task(self):
        person = self.env["medilab.person"].create({"name": "Planner", "login": "planner.reminder"})
        start = fields.Datetime.now() + timedelta(minutes=20)
        task = self.env["medilab.task"].create(
            {
                "type_id": self.task_type.id,
                "name": "Move",
                "assignee_id": person.id,
                "planned_start": start,
            }
        )
        event = self.env["calendar.event"].search([("medilab_task_id", "=", task.id)])
        moved = start + timedelta(minutes=15)
        event.write({"start": moved, "stop": moved + timedelta(hours=1)})
        self.assertEqual(task.planned_start, event.start)
        self.assertEqual(task.planned_end, event.stop)
        event.unlink()
        self.assertFalse(task.planned_start)
        self.assertFalse(task.planned_end)

    def test_a_cancelled_email_is_not_retried(self):
        self.user.notification_type = "email"
        task = self._task()
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "cancelled-mail", "Body", partners=self.user.partner_id
        )
        mail = self.env["mail.mail"].search([("email_to", "=", self.user.email)], order="id desc", limit=1)
        item = self.env["medilab.job.item"].search([("item_key", "=", f"mail:{mail.id}")], limit=1)
        mail.sudo().write({"state": "cancel"})
        with self.assertRaises(PermanentJobError):
            item.job_id._handle_notifications_email(item)

    def test_a_push_is_sent_and_waits_when_firebase_is_not_configured(self):
        device = push_token(self.env, self.user, "token-sent")
        self.env["medilab.notification.preference"].with_user(self.user).set_own(self.event, "push", True)
        task = self._task()
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "push-sent", "Body", partners=self.user.partner_id
        )
        delivery = self.env["medilab.push.delivery"].search([("mobile_device_id", "=", device.id)])
        item = self.env["medilab.job.item"].search([("item_key", "=", f"delivery:{delivery.id}")], limit=1)
        client = FirebaseClient(_Credentials(), "project")
        with (
            patch(
                "odoo.addons.sol_laboratory.models.notifications.scheduled_job.firebase_client_from_env",
                return_value=client,
            ),
            patch.object(client, "send"),
        ):
            self.assertIsNone(item.job_id._handle_notifications_push(item))
        self.assertEqual(delivery.status, "sent")

        waiting = push_token(self.env, self.user, "token-wait", "ios")
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, task, "push-wait", "Body", partners=self.user.partner_id
        )
        delivery = self.env["medilab.push.delivery"].search([("mobile_device_id", "=", waiting.id)])
        item = self.env["medilab.job.item"].search([("item_key", "=", f"delivery:{delivery.id}")], limit=1)
        with patch(
            "odoo.addons.sol_laboratory.models.notifications.scheduled_job.firebase_client_from_env",
            return_value=None,
        ):
            self.assertTrue(item.job_id._handle_notifications_push(item))
        self.assertEqual(delivery.status, "pending")
        waiting.active = False
        self.assertIsNone(item.job_id._handle_notifications_push(item))
        self.assertEqual(delivery.status, "skipped")

    def test_a_user_changes_only_their_own_enabled_channel(self):
        preferences = self.env["medilab.notification.preference"]
        own = preferences.with_user(self.user).set_own(self.event, CHANNEL_EMAIL, True)
        own.with_user(self.user).write({"enabled": False})
        self.assertFalse(own.enabled)

        other = self.env["res.users"].create(
            {
                "name": "Other notifier",
                "login": "other.notifier",
                "email": "other.notifier@example.com",
                "group_ids": [(6, 0, self.env.ref("base.group_user").ids)],
            }
        )
        theirs = preferences.with_user(other).set_own(self.event, CHANNEL_EMAIL, True)
        with self.assertRaises(AccessError):
            theirs.with_user(self.user).write({"enabled": False})
        with self.assertRaises(AccessError):
            (own | theirs).with_user(self.user).write({"enabled": True})
        with self.assertRaises(AccessError):
            own.with_user(self.user).write({"channel": "push"})

        mandatory = self.env["mail.message.subtype"]._event(EVENT_TEST_REPORT_ISSUED)
        required = preferences.with_user(self.user).set_own(mandatory, CHANNEL_EMAIL, True)
        with self.assertRaises(UserError):
            required.with_user(self.user).write({"enabled": False})
        with self.assertRaises(UserError):
            preferences.with_user(self.user).set_own(mandatory, CHANNEL_EMAIL, False)
        self.assertTrue(required.enabled)

    def test_brevo_uses_starttls_and_does_not_store_the_password(self):
        from odoo.tools import config

        password = "brevo-secret"
        captured = {}

        def capture(self, host=None, port=None, user=None, password=None, encryption=None, **kwargs):
            captured.update(host=host, port=port, user=user, password=password, encryption=encryption)
            return

        present = {
            BREVO_SMTP_HOST: "smtp-relay.brevo.com",
            BREVO_SMTP_PORT: "587",
            BREVO_SMTP_USER: "sender@example.com",
            BREVO_SMTP_PASSWORD: password,
        }
        servers = self.env["ir.mail_server"].sudo().search([])
        servers.write({"active": False})
        previous = config.get("smtp_password")
        with (
            patch.dict(os.environ, present),
            patch("odoo.addons.base.models.ir_mail_server.IrMail_Server._connect__", capture),
            self.assertLogs("odoo.addons.sol_laboratory.models.system.ir_mail_server", level="INFO") as logged,
        ):
            self.env["ir.mail_server"]._connect__()
        self.assertEqual(captured["host"], "smtp-relay.brevo.com")
        self.assertEqual(captured["port"], 587)
        self.assertEqual(captured["encryption"], "starttls")
        self.assertEqual(captured["password"], password)
        self.assertNotIn(password, "\n".join(logged.output))
        self.assertEqual(config.get("smtp_password"), previous)

        present[BREVO_SMTP_PORT] = "465"
        with (
            patch.dict(os.environ, present),
            patch("odoo.addons.base.models.ir_mail_server.IrMail_Server._connect__", capture),
        ):
            self.env["ir.mail_server"]._connect__()
        self.assertEqual(captured["encryption"], "ssl")
        self.assertEqual(captured["port"], 465)

        with patch.dict(os.environ, {BREVO_SMTP_PORT: "nope", BREVO_SMTP_HOST: "smtp-relay.brevo.com"}):
            with self.assertRaises(UserError):
                self.env["ir.mail_server"]._connect__()

    def test_role_and_department_holders_receive_one_notification(self):
        department = self.env["hr.department"].create({"name": "Notify chemistry"})
        role = self.env["medilab.role"].create({"name": "Notify holders", "code": "notify_holders"})
        both = self._person("notify.both", department)
        role_only = self._person("notify.role")
        department_only = self._person("notify.dept", department)
        self.env["medilab.person"].create({"name": "No login", "department_id": department.id})
        both.role_ids = role
        role_only.role_ids = role
        self.env["medilab.notification.event.recipient"].create(
            [
                {"event_id": self.event.id, "role_id": role.id},
                {"event_id": self.event.id, "department_id": department.id},
            ]
        )
        self.env["medilab.notification.preference"].create(
            {"user_id": role_only.user_id.id, "event_id": self.event.id, "channel": "email", "enabled": False}
        )
        role_only.user_id.notification_type = "email"

        message = self.env["mail.message"].raise_event(EVENT_TASK_REMINDER, self._task(), "roles", "Body")
        partners = message.notification_ids.mapped("res_partner_id")

        self.assertEqual(
            len(message.notification_ids.filtered(lambda item: item.res_partner_id == both.user_id.partner_id)), 1
        )
        self.assertIn(department_only.user_id.partner_id, partners)
        self.assertNotIn(role_only.user_id.partner_id, partners)

    def test_opening_the_popup_marks_it_read_and_opens_the_document(self):
        task = self._task()
        with patch.object(type(self.user), "_bus_send") as sent:
            message = self.env["mail.message"].raise_event(
                EVENT_TASK_REMINDER, task, "popup", "Body", partners=self.user.partner_id
            )
        notification = message.notification_ids.filtered(lambda item: item.res_partner_id == self.user.partner_id)
        self.assertTrue(sent.called)
        action = assert_instance(notification.with_user(self.user).action_open_document(), dict)
        self.assertTrue(notification.is_read)
        self.assertEqual((action["res_model"], action["res_id"]), (task._name, task.id))
        stranger = self.env["res.users"].create(
            {"name": "Stranger", "login": "stranger.popup", "group_ids": [(6, 0, self.env.ref("base.group_user").ids)]}
        )
        with self.assertRaises(AccessError):
            notification.with_user(stranger).action_open_document()

    def _person(self, login, department=None):
        values = {"name": login, "login": login}
        if department:
            values["department_id"] = department.id
        person = self.env["medilab.person"].create(values)
        person.user_id.partner_id.email = f"{login}@example.com"
        person.user_id.notification_type = "inbox"
        return person

    def _task(self):
        department = self.env["hr.department"].create({"name": "Notify"})
        return self.env["medilab.task"].create(
            {"type_id": self.task_type.id, "name": "Notify", "department_id": department.id}
        )


@tagged("post_install", "-at_install")
class TestBrevoWebhook(EnglishVisitor):
    def test_opening_the_corrected_address_confirmation_link_resumes_email(self):
        partner = self.env["res.partner"].create({"name": "Confirmed customer", "email": "old@example.com"})
        partner.email_bounced = True
        with patch(
            "odoo.addons.sol_laboratory.models.notifications.res_partner.secrets.token_urlsafe", return_value="token"
        ):
            partner.write({"email": "new@example.com"})

        response = self.url_open("/medilab/email/confirm/token")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Email address confirmed", response.text)
        self.assertFalse(partner.email_bounced)

    def test_a_missing_token_rejects_the_webhook(self):
        with patch.dict(os.environ, {BREVO_WEBHOOK_TOKEN: ""}):
            response = self.url_open(
                "/medilab/brevo/webhook",
                data=b"{}",
                headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
            )
        self.assertEqual(response.status_code, 401)

    def test_a_body_that_is_not_json_is_rejected(self):
        with patch.dict(os.environ, {BREVO_WEBHOOK_TOKEN: "secret"}):
            response = self.url_open(
                "/medilab/brevo/webhook",
                data=b"not-json",
                headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
            )
        self.assertEqual(response.status_code, 400)

    def test_a_bounce_flags_only_the_matched_partner(self):
        with patch.dict(os.environ, {BREVO_WEBHOOK_TOKEN: "secret"}):
            self._bounce_only_the_matched_partner()

    def _bounce_only_the_matched_partner(self):
        partner = self.env["res.partner"].create({"name": "Bounced", "email": "bounced@example.com"})
        other = self.env["res.partner"].create({"name": "Other", "email": "other@example.com"})
        task_type = self.env["medilab.task.type"].search([], limit=1)
        department = self.env["hr.department"].create({"name": "Bounce"})
        task = self.env["medilab.task"].create(
            {"type_id": task_type.id, "name": "Bounce", "department_id": department.id}
        )
        message = self.env["mail.message"].raise_event("task.reminder", task, "bounce-1", "Body", partners=partner)
        notification = message.notification_ids.filtered(lambda item: item.res_partner_id == partner)
        self.assertEqual(len(notification), 1)
        response = self.url_open(
            "/medilab/brevo/webhook",
            data=(
                '{"event":"hardBounce","email":"bounced@example.com","X-Mailin-custom":"notification:%s"}'
                % notification.id
            ).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(partner.email_bounced)
        self.assertFalse(other.email_bounced)
        self.assertEqual(notification.brevo_status, "bounced")
        again = self.url_open(
            "/medilab/brevo/webhook",
            data=(
                '{"event":"delivered","email":"bounced@example.com","X-Mailin-custom":"notification:%s"}'
                % notification.id
            ).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
        )
        self.assertEqual(again.status_code, 200)
        self.assertEqual(notification.brevo_status, "bounced")
        wrong = self.url_open(
            "/medilab/brevo/webhook",
            data=(
                '{"event":"hardBounce","email":"other@example.com","X-Mailin-custom":"notification:%s"}'
                % notification.id
            ).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer secret"},
        )
        self.assertEqual(wrong.status_code, 200)
        self.assertFalse(other.email_bounced)
