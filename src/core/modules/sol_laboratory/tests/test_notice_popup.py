import json
from secrets import token_urlsafe
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_IR_CONFIG_PARAMETER,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_PUSH,
    MODEL_MAIL_PUSH_DEVICE,
    MODEL_RES_PARTNER,
    MODEL_RES_USERS,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_TASK_REMINDER,
    EVENT_TEST_RESULT_REJECTED,
    INBOX_BUS_NOTIFICATION,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestNoticePopup(TransactionCase):
    """A notice in a person's Odoo inbox reaches their open web client as Odoo's own inbox message does: the bus
    message the client adds to the inbox, counts and pops up, and a push to the browsers they allowed notifications
    in."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.inbox = cls.staff("popup.inbox", "inbox")
        cls.emailed = cls.staff("popup.email", "email")
        department = cls.env[MODEL_DEPARTMENT].create({"name": "Pop-ups"})
        cls.task = cls.env[MODEL_TASK].create(
            {
                "type_id": cls.env[MODEL_TASK_TYPE].search([], limit=1).id,
                "name": "Pop-up",
                "department_id": department.id,
            }
        )
        parameters = cls.env[MODEL_IR_CONFIG_PARAMETER].sudo()
        parameters.set_str("mail.web_push_vapid_private_key", token_urlsafe())
        parameters.set_str("mail.web_push_vapid_public_key", token_urlsafe())

    @classmethod
    def staff(cls, login, notification_type):
        user = cls.env[MODEL_RES_USERS].create(
            {
                "name": login,
                "login": login,
                "email": f"{login}@example.com",
                "notification_type": notification_type,
                "group_ids": [(6, 0, cls.env.ref("base.group_user").ids)],
            }
        )
        cls.env[MODEL_MAIL_PUSH_DEVICE].sudo().create(
            {"partner_id": user.partner_id.id, "endpoint": f"https://push.example.com/{login}", "keys": "{}"}
        )
        return user

    def raise_notice(self, *users, key="popup", event=EVENT_TASK_REMINDER):
        """Raise the event, a task reminder by default, to the users; yields the message and the bus messages sent, as
        (user, type, payload)."""
        partners = self.env[MODEL_RES_PARTNER].browse([user.partner_id.id for user in users])
        with patch.object(type(self.env[MODEL_RES_USERS]), "_bus_send", autospec=True) as sent:
            message = self.env[MODEL_MAIL_MESSAGE].raise_event(
                event, self.task, key, "<p>Starts soon.</p>", partners=partners
            )
        return message, [(call.args[0], call.args[1], call.args[2]) for call in sent.call_args_list]

    def browser_pushes(self, user):
        return self.env[MODEL_MAIL_PUSH].sudo().search([("mail_push_device_id.partner_id", "=", user.partner_id.id)])

    def test_an_inbox_user_receives_the_message_the_web_client_adds_to_the_inbox(self):
        message, sent = self.raise_notice(self.inbox)

        inbox = [(user, payload) for user, kind, payload in sent if kind == INBOX_BUS_NOTIFICATION]
        self.assertEqual([user for user, _payload in inbox], [self.inbox])
        payload = inbox[0][1]
        self.assertEqual(payload["message_id"], message.id)
        stored = [item for item in payload["store_data"].as_dict()["mail.message"] if item["id"] == message.id]
        self.assertEqual(len(stored), 1)
        self.assertTrue(stored[0]["needaction"])
        self.assertEqual((stored[0]["model"], stored[0]["res_id"]), (MODEL_TASK, self.task.id))
        self.assertEqual(stored[0]["body"], ["markup", "<p>Starts soon.</p>"])

    def test_an_inbox_user_is_pushed_to_the_browsers_they_allowed(self):
        message, _sent = self.raise_notice(self.inbox)

        push = self.browser_pushes(self.inbox)
        self.assertEqual(len(push), 1)
        payload = json.loads(assert_instance(push.payload, str))
        self.assertIn(self.task.display_name, payload["title"])
        self.assertEqual(payload["options"]["body"], "Starts soon.")
        self.assertEqual(payload["options"]["data"], {"model": MODEL_TASK, "res_id": self.task.id})
        notification = message.notification_ids.filtered(lambda item: item.res_partner_id == self.inbox.partner_id)
        self.assertEqual(notification.notification_type, "inbox")

    def test_a_user_notified_by_email_gets_no_inbox_message_nor_browser_push(self):
        _message, sent = self.raise_notice(self.emailed)
        _mandatory, sent_mandatory = self.raise_notice(
            self.emailed, key="popup-mandatory", event=EVENT_TEST_RESULT_REJECTED
        )
        sent += sent_mandatory

        self.assertFalse([kind for _user, kind, _payload in sent if kind == INBOX_BUS_NOTIFICATION])
        self.assertFalse(self.browser_pushes(self.emailed))

    def test_the_author_is_not_pushed_their_own_notice(self):
        self.env = self.env(user=self.inbox)
        _message, sent = self.raise_notice(self.inbox)

        self.assertEqual([user for user, kind, _payload in sent if kind == INBOX_BUS_NOTIFICATION], [self.inbox])
        self.assertFalse(self.browser_pushes(self.inbox))
