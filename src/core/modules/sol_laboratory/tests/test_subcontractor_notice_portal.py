import re
from secrets import token_urlsafe

from odoo.fields import Domain
from odoo.tests import HttpCase, new_test_user, tagged

from .dispatch_case import DispatchCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_NOTIFICATION,
    MODEL_NOTIFICATION_PREFERENCE,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    CHANNEL_EMAIL,
    CHANNEL_POPUP,
    EVENT_DISPATCH_OVERDUE,
    EVENT_DISPATCH_SENT,
    EVENT_DISPATCH_TEST_CANCELLED,
    EVENT_TEST_RESULT_REJECTED,
)

COUNT = re.compile(r'o_medilab_notification_count"[^>]*>([^<]+)<')


@tagged("post_install", "-at_install")
class TestSubcontractorNoticePortal(HttpCase, DispatchCase):
    """Northern's Nguyen Thi Lan finds a sent dispatch in the portal bell and chooses where her notices reach her."""

    def sign_in(self, user):
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

    def sent_notice(self, dispatch):
        """Nguyen Thi Lan's notice that the dispatch was sent."""
        notices = self.env[MODEL_MAIL_NOTIFICATION].sudo()
        return notices.search(
            notices._portal_domain(self.northern_user)
            & Domain("mail_message_id.notification_key", "=", f"subcontract_dispatch:{dispatch.id}:sent")
        )

    def test_a_sent_dispatch_is_counted_in_the_bell_and_opens_the_dispatch(self):
        dispatch = self.send_dispatch(self.outsource())
        notice = self.sent_notice(dispatch)
        self.sign_in(self.northern_user)

        home = self.url_open("/my/dispatches").text
        opened = self.url_open(f"/my/notifications/{notice.id}/open")

        self.assertEqual(len(notice), 1)
        self.assertEqual(COUNT.findall(home), ["1"])
        self.assertIn(f"Dispatch sent – {dispatch.code}", home)
        self.assertTrue(opened.url.endswith(f"/my/dispatches/{dispatch.id}"))
        self.assertNotIn(self.customer.name, opened.text)

    def test_another_subcontractors_person_neither_counts_nor_opens_the_notice(self):
        notice = self.sent_notice(self.send_dispatch(self.outsource()))
        self.sign_in(self.southern_user)

        response = self.url_open(f"/my/notifications/{notice.id}/open", allow_redirects=False)

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(COUNT.search(self.url_open("/my/dispatches").text))

    def test_the_preferences_list_only_the_subcontractor_events_and_lock_the_rejection(self):
        self.sign_in(self.northern_user)

        page = self.url_open("/my/notifications").text

        self.assertIn('id="subcontractor-preferences"', page)
        rows = re.findall(r'<tr id="event-([^"]+)"', page)
        self.assertEqual(
            rows,
            [EVENT_DISPATCH_SENT, EVENT_DISPATCH_TEST_CANCELLED, EVENT_DISPATCH_OVERDUE, EVENT_TEST_RESULT_REJECTED],
        )
        rejection = page[page.index(f'id="event-{EVENT_TEST_RESULT_REJECTED}"') :]
        self.assertIn("disabled", rejection[: rejection.index("</tr>")])

    def test_saving_turns_a_channel_of_an_event_off(self):
        self.sign_in(self.northern_user)
        kept = {
            f"{code}:{channel}": "on"
            for code in (EVENT_DISPATCH_TEST_CANCELLED, EVENT_DISPATCH_OVERDUE)
            for channel in (CHANNEL_EMAIL, CHANNEL_POPUP)
        }

        saved = self.url_open(
            "/my/notifications/subcontractor",
            data={**kept, f"{EVENT_DISPATCH_SENT}:{CHANNEL_POPUP}": "on", "csrf_token": self.csrf_token()},
        )

        self.assertEqual(saved.status_code, 200)
        dispatch = self.send_dispatch(self.outsource())
        message = self.env[MODEL_MAIL_MESSAGE].search(
            [("notification_key", "=", f"subcontract_dispatch:{dispatch.id}:sent")]
        )
        lan = message.notification_ids.filtered(
            lambda notification: notification.res_partner_id == self.northern_user.partner_id
        )
        self.assertFalse(lan.mail_mail_id)
        self.assertTrue(lan.portal_visible)

    def test_a_portal_user_of_no_subcontractor_saves_no_subcontractor_choice(self):
        visitor = new_test_user(self.env, login="an.portal", groups="base.group_portal")
        self.sign_in(visitor)

        saved = self.url_open(
            "/my/notifications/subcontractor",
            data={f"{EVENT_DISPATCH_SENT}:{CHANNEL_POPUP}": "on", "csrf_token": self.csrf_token()},
        )

        self.assertNotIn("saved=1", saved.url)
        self.assertNotIn('id="subcontractor-preferences"', saved.text)
        self.assertFalse(self.env[MODEL_NOTIFICATION_PREFERENCE].search([("user_id", "=", visitor.id)]))
