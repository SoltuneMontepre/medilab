import re
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import TransactionCase, tagged
from odoo.tools import formataddr

from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_REMINDER
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime

SECONDS = re.compile(r"\d{1,2}:\d{2}:\d{2}")


@tagged("post_install", "-at_install")
class TestNotificationEmail(TransactionCase):
    """The layout, sender, subject and language of the emails that tell people of a notice."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("vi_VN")
        cls.env["ir.module.module"]._load_module_terms(["sol_laboratory"], ["vi_VN"], overwrite=True)
        cls.company = cls.env.company
        cls.company.write({"email": "lab@medilab.example", "phone": "028 1234 5678"})
        cls.event = cls.env["mail.message.subtype"]._event(EVENT_TASK_REMINDER)
        cls.organiser = cls.staff("Organiser", "organiser.email", "en_US", "Asia/Ho_Chi_Minh")
        cls.organiser.partner_id.phone = "0901 234 567"
        cls.start = fields.Datetime.now().replace(microsecond=0) + timedelta(days=1)
        cls.keys = 0

    @classmethod
    def staff(cls, name, login, lang, tz):
        user = cls.env["res.users"].create(
            {
                "name": name,
                "login": login,
                "email": f"{login}@medilab.example",
                "lang": lang,
                "tz": tz,
                "notification_type": "email",
                "group_ids": [(6, 0, cls.env.ref("base.group_user").ids)],
            }
        )
        user.partner_id.email = f"{login}@medilab.example"
        return user

    def raise_notice(self, document, partners, reference=None):
        self.keys += 1
        start = self.start
        self.env["mail.message"].raise_event(
            EVENT_TASK_REMINDER,
            document,
            f"email-layout-{self.keys}",
            lambda env: env._("Starts at %(start)s.", start=notice_datetime(env, start)),
            partners=partners,
            reference=reference,
        )

    def mail_to(self, partner):
        return self.env["mail.mail"].search([("email_to", "=", partner.email)], order="id desc", limit=1)

    def sent(self, partner):
        """The email as it leaves for the partner."""
        return self.mail_to(partner)._prepare_outgoing_list()[0]

    def meeting(self, **values):
        return self.env["calendar.event"].create(
            {
                "name": "Quality review",
                "start": self.start,
                "stop": self.start + timedelta(hours=1),
                "user_id": self.organiser.id,
                **values,
            }
        )

    def test_a_staff_email_opens_the_document_and_links_the_notification_settings(self):
        meeting = self.meeting()
        self.raise_notice(meeting, self.organiser.partner_id)

        mail = self.mail_to(self.organiser.partner_id)

        self.assertEqual(self.sent(self.organiser.partner_id)["subject"], f"{self.event.name} – Quality review")
        self.assertEqual(mail.email_from, formataddr((self.company.name, "lab@medilab.example")))
        self.assertIn(f"/logo.png?company={self.company.id}", str(mail.body_html or ""))
        self.assertIn("Open document", str(mail.body_html or ""))
        self.assertIn(f"/mail/view?model=calendar.event&amp;res_id={meeting.id}", str(mail.body_html or ""))
        self.assertIn("/odoo/action-sol_laboratory.action_medilab_notification_preference", str(mail.body_html or ""))
        self.assertNotIn("Dear", str(mail.body_html or ""))
        self.assertNotIn("Kind regards", str(mail.body_html or ""))

    def test_an_email_leaves_once_and_replies_reach_the_company_without_a_person_in_charge(self):
        bot = self.env.ref("base.user_root")
        self.raise_notice(self.meeting(user_id=bot.id), self.organiser.partner_id)

        sent = self.mail_to(self.organiser.partner_id)._prepare_outgoing_list()

        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["partner_id"], self.organiser.partner_id)
        self.assertEqual(sent[0]["reply_to"], formataddr((self.company.name, "lab@medilab.example")))

    def test_a_technical_user_never_signs_a_customer_email(self):
        customer = self.env["res.partner"].create({"name": "Le Van Khoa", "email": "khoa@nuocsach.example"})
        self.raise_notice(self.meeting(user_id=self.env.ref("base.user_root").id), customer)

        body = str(self.mail_to(customer).body_html or "")

        self.assertNotIn("OdooBot", body)
        self.assertIn(f"contact {self.company.name}", body)

    def test_each_recipient_reads_the_email_in_their_language_and_time_zone_without_seconds(self):
        english = self.staff("English", "english.email", "en_US", "Asia/Ho_Chi_Minh")
        vietnamese = self.staff("Vietnamese", "vietnamese.email", "vi_VN", "Asia/Tokyo")
        self.raise_notice(self.meeting(), english.partner_id | vietnamese.partner_id)

        for user in (english, vietnamese):
            env = self.env(context=dict(self.env.context, lang=user.lang, tz=user.tz))
            mail = self.mail_to(user.partner_id)
            self.assertIn(
                env._("Starts at %(start)s.", start=notice_datetime(env, self.start)), str(mail.body_html or "")
            )
            self.assertTrue(
                self.sent(user.partner_id)["subject"].startswith(self.event.with_context(lang=user.lang).name)
            )
            self.assertFalse(SECONDS.search(str(mail.body_html or "")), user.lang)
        self.assertNotEqual(self.sent(english.partner_id)["subject"], self.sent(vietnamese.partner_id)["subject"])

    def test_a_customer_without_a_portal_account_is_greeted_signed_for_and_told_whom_to_ask(self):
        customer = self.env["res.partner"].create({"name": "Pham Thi Hoa", "email": "hoa@nuocsach.example"})
        self.raise_notice(self.meeting(), customer, reference="BG-0037")

        mail = self.mail_to(customer)

        self.assertEqual(self.sent(customer)["subject"], f"{self.event.name} – BG-0037")
        self.assertEqual(self.sent(customer)["reply_to"], self.organiser.email_formatted)
        self.assertIn("Dear Pham Thi Hoa,", str(mail.body_html or ""))
        self.assertIn("Kind regards,", str(mail.body_html or ""))
        self.assertIn("If you have any questions, contact Organiser: 0901 234 567", str(mail.body_html or ""))
        self.assertNotIn("/mail/view", str(mail.body_html or ""))
        self.assertNotIn("notification_preference", str(mail.body_html or ""))

    def test_a_notice_about_a_person_names_no_document(self):
        partner = self.organiser.partner_id
        self.raise_notice(partner, partner)

        self.assertEqual(self.sent(partner)["subject"], self.event.name)
        self.assertNotIn("/mail/view", str(self.mail_to(partner).body_html or ""))

    def test_a_company_without_a_logo_shows_the_medilab_mark(self):
        self.company.logo = False
        self.raise_notice(self.meeting(), self.organiser.partner_id)

        self.assertIn(
            "/sol_laboratory/static/description/icon.png", str(self.mail_to(self.organiser.partner_id).body_html or "")
        )

    def test_a_corrected_address_is_asked_to_confirm_with_a_button(self):
        partner = self.env["res.partner"].create({"name": "Bounced customer", "email": "old@example.com"})
        partner.email_bounced = True
        with patch("secrets.token_urlsafe", return_value="confirm-token"):
            partner.write({"email": "new@example.com"})

        mail = self.env["mail.mail"].search([("email_to", "=", "new@example.com"), ("email_confirmation", "=", True)])

        self.assertIn("Confirm email address", str(mail.body_html or ""))
        self.assertIn("medilab/email/confirm/confirm-token", str(mail.body_html or ""))
        self.assertIn("Dear Bounced customer,", str(mail.body_html or ""))
        self.assertEqual(mail.email_from, formataddr((self.company.name, "lab@medilab.example")))
        self.assertEqual(mail._prepare_outgoing_list()[0]["reply_to"], mail.email_from)

    def test_a_booking_sends_no_calendar_invitation_and_a_meeting_sends_one_in_the_layout(self):
        guest = self.staff("Guest", "guest.email", "en_US", "Asia/Ho_Chi_Minh")
        room = self.env["medilab.location"].create(
            {"name": "Meeting Room E", "code": "ROOM-EMAIL", "is_bookable": True}
        )
        self.meeting(name="Room booking", location_id=room.id, partner_ids=[(4, guest.partner_id.id)])
        self.meeting(name="Team meeting", partner_ids=[(4, guest.partner_id.id)])

        self.assertFalse(self.env["mail.mail"].search([("subject", "ilike", "Room booking")]))

        invitation = self.env["mail.mail"].search([("subject", "ilike", "Team meeting")], limit=1)
        self.assertTrue(invitation)
        self.assertIn(f"/logo.png?company={self.company.id}", str(invitation.body_html or ""))
        self.assertNotIn("notification_preference", str(invitation.body_html or ""))
