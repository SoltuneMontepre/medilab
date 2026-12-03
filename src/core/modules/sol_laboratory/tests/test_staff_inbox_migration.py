from pathlib import Path

from odoo.fields import Command
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_MAIL_NOTIFICATION, MODEL_RES_USERS

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.77.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestStaffInboxMigration(TransactionCase):
    """The upgrade that puts the laboratory's people on notifications in the application, after the notices already
    e-mailed to them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        users = cls.env[MODEL_RES_USERS]
        cls.staff = users.create(
            {
                "name": "Staff",
                "login": "inbox.migration.staff",
                "notification_type": "email",
                "group_ids": [Command.set(cls.env.ref("base.group_user").ids)],
            }
        )
        cls.customer = users.create(
            {
                "name": "Customer",
                "login": "inbox.migration.customer",
                "group_ids": [Command.set(cls.env.ref("base.group_portal").ids)],
            }
        )
        messages = (
            cls.env[MODEL_MAIL_MESSAGE]
            .sudo()
            .create([{"body": "Old", "message_type": "notification"} for _ in range(3)])
        )
        notifications = cls.env[MODEL_MAIL_NOTIFICATION].sudo()
        cls.staff_emailed = notifications.create(
            {"mail_message_id": messages[0].id, "res_partner_id": cls.staff.partner_id.id, "notification_type": "email"}
        )
        cls.staff_inbox = notifications.create(
            {"mail_message_id": messages[1].id, "res_partner_id": cls.staff.partner_id.id, "notification_type": "inbox"}
        )
        cls.customer_emailed = notifications.create(
            {
                "mail_message_id": messages[2].id,
                "res_partner_id": cls.customer.partner_id.id,
                "notification_type": "email",
                "portal_visible": True,
            }
        )

    def migrate(self):
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.76.0")
        self.env.invalidate_all()

    def test_staff_move_to_the_application_and_customers_stay_on_email(self):
        self.migrate()
        self.assertEqual(self.staff.notification_type, "inbox")
        self.assertEqual(self.customer.notification_type, "email")

    def test_the_counter_of_a_moved_user_shows_only_their_unread_notices_in_the_application(self):
        self.assertEqual(self.staff.partner_id._get_needaction_count(), 2)
        self.migrate()
        self.assertTrue(self.staff_emailed.is_read)
        self.assertFalse(self.staff_inbox.is_read)
        self.assertEqual(self.staff.partner_id._get_needaction_count(), 1)

    def test_a_customers_notice_stays_unread(self):
        self.migrate()
        self.assertFalse(self.customer_emailed.is_read)

    def test_a_moved_user_can_choose_email_again(self):
        self.migrate()
        self.staff.with_user(self.staff).write({"notification_type": "email"})
        self.assertEqual(self.staff.notification_type, "email")

    def test_running_it_twice_changes_nothing_more(self):
        self.migrate()
        self.migrate()
        self.assertEqual(self.staff.notification_type, "inbox")
        self.assertEqual((self.staff_emailed.is_read, self.staff_inbox.is_read), (True, False))
        self.assertFalse(self.customer_emailed.is_read)
