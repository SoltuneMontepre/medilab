import re
from secrets import token_urlsafe

from odoo.fields import Domain
from odoo.tests import HttpCase, tagged

from .dispatch_case import DispatchCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_NOTIFICATION

COUNT = re.compile(r'o_medilab_notification_count"[^>]*>([^<]+)<')
REASON = "The blank was contaminated; measure it again."


def count(text):
    """The number on the bell's badge, or None when it shows none."""
    found = COUNT.search(text)
    return found.group(1) if found else None


@tagged("post_install", "-at_install")
class TestPortalBellDispatch(HttpCase, DispatchCase):
    """A subcontractor's person finds the rejection of a result they entered in the bell, which opens its dispatch."""

    def rejected(self):
        dispatch = self.receive_dispatch(self.outsource())
        result = self.enter_on_portal(dispatch, "7")
        notices = self.env[MODEL_MAIL_NOTIFICATION].sudo()
        # She has read the notice that the dispatch was sent.
        notices._portal_mark_all_read(self.northern_user)
        self.as_person(result, self.head).action_reject(REASON)
        notice = notices.search(
            notices._portal_domain(self.northern_user)
            & Domain("mail_message_id.notification_key", "=", f"test_result:{result.id}:rejected")
        )
        return dispatch, notice

    def sign_in(self, user):
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

    def test_the_rejection_is_counted_in_the_subcontractors_bell(self):
        _dispatch, notice = self.rejected()
        self.sign_in(self.northern_user)

        page = self.url_open("/my/dispatches").text

        self.assertEqual(len(notice), 1)
        self.assertEqual(count(page), "1")
        self.assertIn(f'id="bell-notification-{notice.id}"', page)
        self.assertIn("Test result rejected", notice._portal_title())
        self.assertIn("Test result rejected", page)

    def test_choosing_the_rejection_opens_its_dispatch_with_the_reason(self):
        dispatch, notice = self.rejected()
        self.sign_in(self.northern_user)

        page = self.url_open(f"/my/notifications/{notice.id}/open")

        self.assertTrue(page.url.endswith(f"/my/dispatches/{dispatch.id}"))
        self.assertIn(REASON, page.text)
        self.assertNotIn(self.customer.name, page.text)
        self.assertIsNone(count(page.text))
        self.assertIn('id="notification-document"', self.url_open(f"/my/notifications/{notice.id}").text)

    def test_another_subcontractors_person_cannot_open_the_rejection(self):
        _dispatch, notice = self.rejected()
        self.sign_in(self.southern_user)

        response = self.url_open(f"/my/notifications/{notice.id}/open", allow_redirects=False)

        self.assertEqual(response.status_code, 404)
        self.assertIsNone(count(self.url_open("/my/dispatches").text))
