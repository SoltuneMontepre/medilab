from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools import SQL

from odoo.addons.sol_laboratory.constants.jobs import CLEANUP_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_IR_CONFIG_PARAMETER,
    MODEL_JOB_ITEM,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_NOTIFICATION,
    MODEL_PERSON,
    MODEL_RES_USERS,
    MODEL_SCHEDULED_JOB,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_REMINDER, EVENT_TEST_REPORT_ISSUED
from odoo.addons.sol_laboratory.constants.settings import DEFAULT_RETENTION_DAYS, NOTIFICATION_RETENTION_PARAMETER
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestStaffInboxDefault(TransactionCase):
    """The laboratory's people receive notices in the application unless they choose e-mail. A notice e-mailed to one
    of them does not count among their unread notices, and a customer's mandatory notice stays in the portal."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.internal = cls.env.ref("base.group_user")
        cls.portal = cls.env.ref("base.group_portal")
        department = cls.env[MODEL_DEPARTMENT].create({"name": "Inbox default"})
        cls.task = cls.env[MODEL_TASK].create(
            {
                "type_id": cls.env[MODEL_TASK_TYPE].search([], limit=1).id,
                "name": "Inbox default",
                "department_id": department.id,
            }
        )
        cls.keys = 0

    def user(self, login, group, **values):
        return self.env[MODEL_RES_USERS].create(
            {
                "name": login,
                "login": login,
                "email": f"{login}@example.com",
                "group_ids": [Command.set(group.ids)],
                **values,
            }
        )

    def raise_notice(self, user, event):
        self.keys += 1
        return self.env[MODEL_MAIL_MESSAGE].raise_event(
            event, self.task, f"inbox-default:{self.keys}", "<p>Notice.</p>", partners=user.partner_id
        )

    @staticmethod
    def notification(message, user):
        return message.notification_ids.filtered(lambda item: item.res_partner_id == user.partner_id)

    def test_a_persons_new_user_receives_notifications_in_the_application(self):
        person = self.env[MODEL_PERSON].create({"name": "Nguyen Van Minh", "login": "inbox.default.person"})
        self.assertEqual(person.user_id.notification_type, "inbox")

    def test_the_administrator_created_before_the_module_receives_notifications_in_the_application(self):
        self.assertEqual(self.env.ref("base.user_admin").notification_type, "inbox")

    def test_a_new_internal_user_receives_notifications_in_the_application(self):
        self.assertEqual(self.user("inbox.default.internal", self.internal).notification_type, "inbox")

    def test_a_portal_user_and_a_chosen_channel_stay_on_email(self):
        self.assertEqual(self.user("inbox.default.portal", self.portal).notification_type, "email")
        chosen = self.user("inbox.default.chosen", self.internal, notification_type="email")
        self.assertEqual(chosen.notification_type, "email")

    def test_a_notice_emailed_to_staff_leaves_their_inbox_counter_unchanged(self):
        staff = self.user("inbox.default.emailed", self.internal, notification_type="email")
        before = staff.partner_id._get_needaction_count()
        for event in (EVENT_TASK_REMINDER, EVENT_TEST_REPORT_ISSUED):
            notification = self.notification(self.raise_notice(staff, event), staff)
            self.assertEqual(notification.notification_type, "email")
            self.assertTrue(notification.is_read)
        self.assertEqual(staff.partner_id._get_needaction_count(), before)

    def test_a_notice_in_the_application_raises_the_counter(self):
        staff = self.user("inbox.default.inbox", self.internal)
        before = assert_instance(staff.partner_id._get_needaction_count(), int)
        notification = self.notification(self.raise_notice(staff, EVENT_TASK_REMINDER), staff)
        self.assertEqual((notification.notification_type, notification.is_read), ("inbox", False))
        self.assertEqual(staff.partner_id._get_needaction_count(), before + 1)

    def test_a_mandatory_customer_notice_stays_in_the_portal_after_the_cleanup_job(self):
        customer = self.user("inbox.default.customer", self.portal)
        message = self.raise_notice(customer, EVENT_TEST_REPORT_ISSUED)
        notification = self.notification(message, customer)
        self.assertEqual((notification.notification_type, notification.is_read), ("email", False))
        self.env.flush_all()
        self.env.cr.execute(
            SQL(
                "UPDATE mail_message SET date = %s WHERE id = %s",
                fields.Datetime.now() - timedelta(days=DEFAULT_RETENTION_DAYS + 1),
                message.id,
            )
        )
        self.env.invalidate_all()
        self.env[MODEL_IR_CONFIG_PARAMETER].set_int(NOTIFICATION_RETENTION_PARAMETER, DEFAULT_RETENTION_DAYS)
        job = self.env[MODEL_SCHEDULED_JOB]._by_key(CLEANUP_JOB)
        self.env[MODEL_JOB_ITEM].search([("job_id", "=", job.id)]).unlink()
        # Two batches, as the cron would call again while items remain.
        job._run_batch()
        job._run_batch()
        self.env.invalidate_all()
        notifications = self.env[MODEL_MAIL_NOTIFICATION]
        self.assertIn(notification, notifications.sudo().search(notifications._portal_domain(customer)))
