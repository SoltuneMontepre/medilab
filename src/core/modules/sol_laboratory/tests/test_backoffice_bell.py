from odoo.exceptions import AccessError, MissingError
from odoo.fields import Command
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_NOTIFICATION,
    MODEL_RES_USERS,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_REMINDER
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestBackofficeBell(TransactionCase):
    """The bell of the application's top bar lists a person's own notices, newest first, without their chats, and
    opening one marks it read and opens its document."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        internal = cls.env.ref("base.group_user")
        cls.staff, cls.other = (
            cls.env[MODEL_RES_USERS].create(
                {
                    "name": login,
                    "login": login,
                    "email": f"{login}@example.com",
                    "group_ids": [Command.set(internal.ids)],
                }
            )
            for login in ("bell.staff", "bell.other")
        )
        department = cls.env[MODEL_DEPARTMENT].create({"name": "Bell"})
        cls.task = cls.env[MODEL_TASK].create(
            {
                "type_id": cls.env[MODEL_TASK_TYPE].search([], limit=1).id,
                "name": "Bell task",
                "department_id": department.id,
            }
        )
        cls.keys = 0

    def raise_notice(self, user):
        type(self).keys += 1
        message = self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TASK_REMINDER, self.task, f"bell:{self.keys}", "<p>Notice.</p>", partners=user.partner_id
        )
        return message.notification_ids.filtered(lambda item: item.res_partner_id == user.partner_id)

    def bell(self, user):
        return self.env[MODEL_MAIL_NOTIFICATION].with_user(user).get_bell_notices()

    def test_the_bell_lists_the_persons_own_notices_newest_first(self):
        first = self.raise_notice(self.staff)
        second = self.raise_notice(self.staff)
        self.raise_notice(self.other)
        notices = self.bell(self.staff)
        self.assertEqual([notice["id"] for notice in notices], [second.id, first.id])
        newest = notices[0]
        self.assertTrue(newest["unread"])
        self.assertEqual(newest["reference"], self.task.display_name)
        self.assertTrue(newest["subject"])
        self.assertTrue(newest["date"])

    def test_a_subject_that_only_names_the_document_is_left_out(self):
        type(self).keys += 1
        message = self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TASK_REMINDER,
            self.task,
            f"bell:{self.keys}",
            "<p>Notice.</p>",
            subject=self.task.display_name,
            partners=self.staff.partner_id,
        )
        notice = message.notification_ids.filtered(lambda item: item.res_partner_id == self.staff.partner_id)
        self.assertEqual(notice._bell_subject(), {"subject": message.subtype_id.name, "detail": ""})

    def test_the_bell_leaves_out_chat_messages(self):
        channel = self.env["discuss.channel"]._create_channel(name="Bell chat", group_id=None)
        channel._add_members(users=self.staff)
        channel.message_post(
            body="Hello", partner_ids=self.staff.partner_id.ids, message_type="comment", subtype_xmlid="mail.mt_comment"
        )
        notice = self.raise_notice(self.staff)
        self.assertEqual([item["id"] for item in self.bell(self.staff)], [notice.id])

    def test_the_bell_lists_at_most_eight_notices(self):
        for _ in range(9):
            self.raise_notice(self.staff)
        self.assertEqual(len(self.bell(self.staff)), 8)

    def test_opening_a_notice_marks_it_read_and_opens_its_document(self):
        notice = self.raise_notice(self.staff)
        action = assert_instance(notice.with_user(self.staff).open_bell_notice(), dict)
        self.assertTrue(notice.is_read)
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_TASK, self.task.id))

    def test_nobody_opens_another_persons_notice(self):
        notice = self.raise_notice(self.other)
        with self.assertRaises(MissingError):
            notice.with_user(self.staff).open_bell_notice()
        self.assertFalse(notice.is_read)

    def test_a_portal_user_has_no_bell(self):
        portal = self.env[MODEL_RES_USERS].create(
            {
                "name": "bell.portal",
                "login": "bell.portal",
                "group_ids": [Command.set(self.env.ref("base.group_portal").ids)],
            }
        )
        self.assertEqual(self.bell(portal), [])
        notice = self.raise_notice(self.staff)
        with self.assertRaises(AccessError):
            notice.with_user(portal).open_bell_notice()
