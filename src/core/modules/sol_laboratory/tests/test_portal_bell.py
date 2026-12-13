import re
from secrets import token_urlsafe

from odoo.tests import HttpCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CUSTOMER,
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_REMINDER, EVENT_TEST_REPORT_ISSUED
from odoo.addons.sol_laboratory.constants.portal import DISPATCHES_PAGE, TEST_REPORTS_PAGE

BELL = 'class="nav-item dropdown o_medilab_notification_bell"'
BELL_ITEM = re.compile(r'id="bell-notification-(\d+)"')
COUNT = re.compile(r'o_medilab_notification_count"[^>]*>([^<]+)<')
CSRF = re.compile(r'name="csrf_token" value="([^"]+)"')
OLD_OPEN = "2026-01-01 00:00:00"


@tagged("post_install", "-at_install")
class TestPortalBell(HttpCase):
    """The bell in the portal header: it counts and lists only the signed-in person's own notices, opens the document a
    notice is about and marks them all read without recording them as seen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        portal = cls.env.ref("base.group_portal")
        cls.customer = cls.env[MODEL_CUSTOMER].create({"name": "An Phu Beverage Co., Ltd.", "is_company": True})
        cls.hoa = cls.portal_user("Nguyen Thi Hoa", "bell.hoa", cls.customer.partner_id, portal)
        cls.khoa = cls.portal_user("Tran Van Khoa", "bell.khoa", cls.customer.partner_id, portal)
        other = cls.env[MODEL_CUSTOMER].create({"name": "Green Farm Co., Ltd.", "is_company": True})
        cls.binh = cls.portal_user("Le Van Binh", "bell.binh", other.partner_id, portal)
        stranger = cls.env["res.partner"].create({"name": "Phu Long Trading", "is_company": True})
        cls.stranger = cls.portal_user("Do Thi Mai", "bell.mai", stranger, portal)
        cls.staff = cls.env["res.users"].create(
            {
                "name": "Pham Van Nam",
                "login": "bell.staff",
                "email": "bell.staff@example.com",
                "group_ids": [(6, 0, cls.env.ref("base.group_user").ids)],
            }
        )
        subtype = cls.env[MODEL_MAIL_MESSAGE_SUBTYPE]
        cls.mandatory = subtype._event(EVENT_TEST_REPORT_ISSUED)
        cls.optional = subtype._event(EVENT_TASK_REMINDER)
        cls.keys = 0

    @classmethod
    def portal_user(cls, name, login, parent, group):
        user = cls.env["res.users"].create({"name": name, "login": login, "group_ids": [(6, 0, group.ids)]})
        user.partner_id.write({"parent_id": parent.id, "email": f"{login}@example.com"})
        return user

    def raise_notice(self, user, subject="Invoice HD-1", event=None, document=None):
        self.keys += 1
        message = self.env[MODEL_MAIL_MESSAGE].raise_event(
            (event or self.mandatory).code,
            document or self.customer.partner_id,
            f"bell-{self.keys}",
            "Body",
            subject=subject,
            partners=user.partner_id,
        )
        return message.notification_ids.filtered(lambda item: item.res_partner_id == user.partner_id)

    def sign_in(self, user):
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

    def page(self, user, path="/my/test-reports"):
        self.sign_in(user)
        return self.url_open(path).text

    def count(self, text):
        found = COUNT.search(text)
        return found.group(1).strip() if found else None

    def test_a_customer_sees_the_bell_counting_only_their_own_unread_notices(self):
        self.raise_notice(self.hoa)
        self.raise_notice(self.hoa, event=self.optional)
        self.raise_notice(self.khoa)
        self.raise_notice(self.binh)

        text = self.page(self.hoa)

        self.assertIn(BELL, text)
        self.assertEqual(self.count(text), "2")

    def test_the_bell_shows_no_badge_when_nothing_is_unread(self):
        text = self.page(self.hoa)

        self.assertIn(BELL, text)
        self.assertIsNone(self.count(text))
        self.assertNotIn("notification-bell-read", text)

    def test_the_bell_lists_the_eight_newest_notices_of_the_person_only(self):
        notices = [self.raise_notice(self.hoa, subject=f"Notice {number}") for number in range(9)]
        theirs = self.raise_notice(self.khoa, subject="Khoa's notice")

        listed = [int(found) for found in BELL_ITEM.findall(self.page(self.hoa))]

        self.assertEqual(listed, [notice.id for notice in reversed(notices[1:])])
        self.assertNotIn(theirs.id, listed)

    def test_choosing_a_notice_opens_its_document_and_lowers_the_count(self):
        reminder = self.raise_notice(self.hoa, event=self.optional)
        notice = self.raise_notice(self.hoa)
        self.sign_in(self.hoa)

        response = self.url_open(f"/my/notifications/{notice.id}/open", allow_redirects=False)

        self.assertIn(response.status_code, (302, 303))
        # The customer's contact has no portal page, so the notice itself opens, and offers no document.
        self.assertTrue(response.headers["Location"].endswith(f"/my/notifications/{notice.id}"))
        self.assertNotIn('id="notification-document"', self.url_open(response.headers["Location"]).text)
        self.env.invalidate_all()
        self.assertTrue(notice.portal_seen_at)
        self.assertTrue(notice.portal_read_at)
        self.assertFalse(reminder.portal_read_at)
        self.assertEqual(self.count(self.url_open("/my/test-reports").text), "1")

    def test_opening_a_notice_again_keeps_when_it_was_first_seen(self):
        notice = self.raise_notice(self.hoa)
        notice._portal_open()
        notice.sudo().write({"portal_seen_at": OLD_OPEN})
        self.sign_in(self.hoa)

        self.url_open(f"/my/notifications/{notice.id}/open")

        self.env.invalidate_all()
        self.assertEqual(str(notice.portal_seen_at), OLD_OPEN)

    def test_mark_all_as_read_empties_the_badge_without_recording_a_first_open(self):
        notices = self.raise_notice(self.hoa) | self.raise_notice(self.hoa, event=self.optional)
        theirs = self.raise_notice(self.khoa)
        text = self.page(self.hoa, "/my/test-reports?page=2")
        token = CSRF.search(text)
        self.assertTrue(token)

        response = self.url_open(
            "/my/notifications/read",
            data={"csrf_token": token and token.group(1), "redirect": "/my/test-reports?page=2"},
        )

        self.assertTrue(response.url.endswith("/my/test-reports?page=2"))
        self.assertIsNone(self.count(response.text))
        self.env.invalidate_all()
        self.assertTrue(all(notices.mapped("portal_read_at")))
        self.assertFalse(any(notices.mapped("portal_seen_at")))
        self.assertFalse(theirs.portal_read_at)
        self.assertNotIn("o_medilab_notification_item is-unread", self.url_open("/my/notifications").text)
        self.assertNotIn('id="portal-notifications"', self.url_open("/my/notifications?filterby=unread").text)

    def test_unread_filter_lists_only_own_unread_notices_and_keeps_its_paging(self):
        unread = [self.raise_notice(self.hoa, subject=f"Unread {number}") for number in range(21)]
        opened = self.raise_notice(self.hoa, subject="Already opened")
        opened._portal_open()
        read = self.raise_notice(self.hoa, subject="Marked read")
        read.sudo().write({"portal_read_at": OLD_OPEN})
        foreign = self.raise_notice(self.khoa, subject="Another person's notice")
        self.sign_in(self.hoa)

        first = self.url_open("/my/notifications?filterby=unread").text
        listed = [int(value) for value in re.findall(r'<li id="notification-(\d+)"', first)]
        self.assertEqual(listed, [item.id for item in reversed(unread[1:])])
        self.assertIn("/my/notifications/page/2?filterby=unread", first)
        second = self.url_open("/my/notifications/page/2?filterby=unread").text
        self.assertIn(f'<li id="notification-{unread[0].id}"', second)
        for excluded in (opened, read, foreign):
            self.assertNotIn(f'<li id="notification-{excluded.id}"', first + second)

    def test_mark_all_as_read_goes_back_to_a_page_of_this_site_only(self):
        self.raise_notice(self.hoa)
        token = CSRF.search(self.page(self.hoa))

        response = self.url_open(
            "/my/notifications/read",
            data={"csrf_token": token and token.group(1), "redirect": "https://example.com/my"},
            allow_redirects=False,
        )

        self.assertNotIn("example.com", response.headers["Location"])

    def test_another_contacts_or_customers_notice_is_not_found_from_the_bell(self):
        notice = self.raise_notice(self.hoa)
        for user in (self.khoa, self.binh):
            self.sign_in(user)
            response = self.url_open(f"/my/notifications/{notice.id}/open", allow_redirects=False)
            self.assertEqual(response.status_code, 404)
        self.env.invalidate_all()
        self.assertFalse(notice.portal_seen_at)
        self.assertFalse(notice.portal_read_at)

    def test_visitors_staff_and_other_portal_users_have_no_bell(self):
        self.raise_notice(self.stranger)
        self.assertNotIn(BELL, self.page(self.stranger))
        self.assertNotIn(BELL, self.page(self.staff, "/my"))
        self.authenticate(None, None)
        self.assertNotIn(BELL, self.url_open("/web/login").text)

    def test_a_notice_about_a_test_report_opens_the_test_reports(self):
        self.assertEqual(self.env[MODEL_TEST_REPORT]._portal_notice_url(), TEST_REPORTS_PAGE)

    def test_a_notice_about_a_dispatch_opens_its_page(self):
        dispatch = self.env[MODEL_SUBCONTRACT_DISPATCH].browse(7)
        self.assertEqual(dispatch._portal_notice_url(), f"{DISPATCHES_PAGE}/7")
