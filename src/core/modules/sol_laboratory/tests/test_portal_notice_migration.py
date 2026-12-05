from datetime import timedelta
from pathlib import Path

from odoo import fields
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_MAIL_NOTIFICATION

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.89.0" / "post-migrate.py"
SEEN = "2026-01-01 08:00:00"


@tagged("post_install", "-at_install")
class TestPortalNoticeMigration(TransactionCase):
    """Notices in the portal when the bell arrives: those created more than 30 days before and never opened start read,
    the others stay as they are."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        portal = cls.env["res.users"].create(
            {"name": "Hoa", "login": "bell.migration", "group_ids": [(6, 0, cls.env.ref("base.group_portal").ids)]}
        )
        messages = (
            cls.env[MODEL_MAIL_MESSAGE]
            .sudo()
            .create([{"body": body, "message_type": "notification"} for body in ("Old", "Old and seen", "Recent")])
        )
        notifications = cls.env[MODEL_MAIL_NOTIFICATION].sudo()
        cls.old, cls.old_seen, cls.recent = notifications.create(
            [
                {
                    "mail_message_id": message.id,
                    "res_partner_id": portal.partner_id.id,
                    "notification_type": "email",
                    "portal_visible": True,
                }
                for message in messages
            ]
        )
        cls.old_seen.write({"portal_seen_at": SEEN})
        cls.env.flush_all()
        now = fields.Datetime.now()
        for notification, days in ((cls.old, 31), (cls.old_seen, 40), (cls.recent, 29)):
            cls.env.cr.execute(
                "UPDATE mail_message SET create_date = %s WHERE id = %s",
                (now - timedelta(days=days), notification.mail_message_id.id),
            )
        cls.env.invalidate_all()

    def migrate(self):
        self.env.flush_all()
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.88.0")
        self.env.invalidate_all()

    def test_a_notice_more_than_30_days_old_starts_read(self):
        self.migrate()
        self.assertTrue(self.old.portal_read_at)
        self.assertFalse(self.old.portal_seen_at)

    def test_a_recent_notice_stays_unread(self):
        self.migrate()
        self.assertFalse(self.recent.portal_read_at)

    def test_a_seen_notice_keeps_when_it_was_first_seen(self):
        self.migrate()
        self.assertEqual(str(self.old_seen.portal_seen_at), SEEN)

    def test_running_it_twice_keeps_the_first_time(self):
        self.migrate()
        first = self.old.portal_read_at
        self.migrate()
        self.assertEqual(self.old.portal_read_at, first)
        self.assertFalse(self.recent.portal_read_at)
