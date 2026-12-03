import os
import secrets
from email.utils import parseaddr
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.tools import config

from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY
from odoo.addons.sol_laboratory.constants.notifications import (
    BREVO_ALLOWED_RECIPIENTS,
    BREVO_CUSTOM_HEADER,
    BREVO_NOTIFICATION_TAG,
    BREVO_SMTP_HOST,
    BREVO_SMTP_PASSWORD,
    BREVO_SMTP_PORT,
    BREVO_SMTP_USER,
    EVENT_TASK_REMINDER,
)

BREVO_HOST = "smtp-relay.brevo.com"
DEFAULT_HOST = "mailpit"
BREVO = {
    BREVO_SMTP_HOST: BREVO_HOST,
    BREVO_SMTP_PORT: "587",
    BREVO_SMTP_USER: "relay@example.com",
    BREVO_SMTP_PASSWORD: secrets.token_urlsafe(),
}
# The production odoo.conf: Mailpit, and the sender on the domain Brevo authenticates.
ODOO_CONF = {
    "smtp_server": DEFAULT_HOST,
    "smtp_port": 1025,
    "smtp_ssl": False,
    "smtp_user": False,
    "smtp_password": False,
    "email_from": "Medilab <no-reply@notify.example.com>",
    "from_filter": "notify.example.com",
}
HELD_BACK = "Email not relayed through Brevo"


class _Smtp:
    """An SMTP connection that keeps what it was asked to send, with the host it was opened to."""

    sent = []

    def __init__(self, host, port, timeout=None):
        self.host = host

    def set_debuglevel(self, level):
        pass

    def starttls(self, context=None):
        pass

    def login(self, user, password):
        pass

    def ehlo_or_helo_if_needed(self):
        pass

    def send_message(self, message, smtp_from, smtp_to_list):
        _Smtp.sent.append({"host": self.host, "smtp_from": smtp_from, "to": smtp_to_list, "message": message})

    def quit(self):
        pass


@tagged("post_install", "-at_install")
class TestBrevoRelay(TransactionCase):
    """Which server an email leaves through, and with which sender and headers."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["ir.mail_server"].sudo().search([]).write({"active": False})
        cls.env["ir.config_parameter"].sudo().set_str("mail.default.from_filter", None)
        task_type = cls.env["medilab.task.type"].search([], limit=1)
        department = cls.env["hr.department"].create({"name": "Brevo relay"})
        cls.task = cls.env["medilab.task"].create(
            {"type_id": task_type.id, "name": "Relay", "department_id": department.id}
        )

    def setUp(self):
        super().setUp()
        _Smtp.sent = []
        server = type(self.env["ir.mail_server"])
        for patcher in (
            patch("smtplib.SMTP", _Smtp),
            patch.object(server, "_disable_send", lambda _self: False),
            patch.dict(config.options, ODOO_CONF),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def send(self, email_to, **values):
        mail = self.env["mail.mail"].create(
            {
                "email_from": '"Le Thi Lan" <lan@staff.example.org>',
                "email_to": email_to,
                "subject": "Quotation",
                "body_html": "<p>Quotation</p>",
                **values,
            }
        )
        mail.send()
        return _Smtp.sent[-1]

    def held_back_entries(self):
        return self.env[MODEL_AUDIT_ENTRY].sudo().search([("note", "ilike", HELD_BACK)])

    def test_an_allowed_recipient_goes_through_brevo_and_any_other_through_the_default_server(self):
        allowed = {**BREVO, BREVO_ALLOWED_RECIPIENTS: "@team.example.com, owner@example.net"}
        with patch.dict(os.environ, allowed):
            to_team = self.send("dev@team.example.com, owner@example.net")
            self.assertFalse(self.held_back_entries())
            to_customer = self.send(
                "dev@team.example.com, buyer@customer.example", model="medilab.task", res_id=self.task.id
            )

        self.assertEqual(to_team["host"], BREVO_HOST)
        self.assertEqual(to_customer["host"], DEFAULT_HOST)
        entry = self.held_back_entries()
        self.assertEqual(len(entry), 1)
        self.assertEqual((entry.document_model, entry.document_id), ("medilab.task", self.task.id))

    def test_without_allowed_recipients_every_email_goes_through_brevo(self):
        with patch.dict(os.environ, {**BREVO, BREVO_ALLOWED_RECIPIENTS: ""}):
            to_team = self.send("dev@team.example.com")
            to_customer = self.send("buyer@customer.example")

        self.assertEqual(to_team["host"], BREVO_HOST)
        self.assertEqual(to_customer["host"], BREVO_HOST)
        self.assertFalse(self.held_back_entries())

    def test_without_brevo_every_email_goes_to_the_default_server(self):
        with patch.dict(os.environ, {BREVO_SMTP_HOST: "", BREVO_ALLOWED_RECIPIENTS: "@team.example.com"}):
            sent = self.send("buyer@customer.example")

        self.assertEqual(sent["host"], DEFAULT_HOST)
        self.assertFalse(self.held_back_entries())

    def test_an_author_outside_the_domain_is_sent_from_it_with_their_name_and_reply_address(self):
        with patch.dict(os.environ, {**BREVO, BREVO_ALLOWED_RECIPIENTS: ""}):
            queued = self.send("buyer@customer.example", reply_to="lan@staff.example.org")
            server = self.env["ir.mail_server"]
            server.send_email(
                server._build_email__(
                    '"Le Thi Lan" <lan@staff.example.org>',
                    ["buyer@customer.example"],
                    "Invoice",
                    "Invoice",
                    reply_to="lan@staff.example.org",
                )
            )
            direct = _Smtp.sent[-1]

        for sent in (queued, direct):
            self.assertEqual(sent["host"], BREVO_HOST)
            self.assertEqual(parseaddr(sent["message"]["From"]), ("Le Thi Lan", "no-reply@notify.example.com"))
            self.assertEqual(sent["message"]["Reply-To"], "lan@staff.example.org")
            self.assertEqual(sent["smtp_from"], "no-reply@notify.example.com")

    def test_each_notified_partner_email_names_its_notification(self):
        first = self.env["res.partner"].create({"name": "First buyer", "email": "first@customer.example"})
        second = self.env["res.partner"].create({"name": "Second buyer", "email": "second@customer.example"})
        notice = self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER, self.task, "brevo-header", "Body", partners=first
        )
        # Odoo sends a few notified emails at once; queued, the email is still there to read.
        posted = second.with_context(mail_notify_force_send=False).message_post(
            body="Quotation", partner_ids=second.ids, message_type="comment"
        )

        for message, partner in ((notice, first), (posted, second)):
            notification = message.notification_ids.filtered(
                lambda item, partner=partner: item.res_partner_id == partner
            )
            self.assertTrue(notification.mail_mail_id)
            emails = notification.mail_mail_id._prepare_outgoing_list()
            headers = next(email["headers"] for email in emails if email["partner_id"] == partner)
            self.assertEqual(headers[BREVO_CUSTOM_HEADER], f"{BREVO_NOTIFICATION_TAG}{notification.id}")
