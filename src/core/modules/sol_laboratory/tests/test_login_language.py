import re
from secrets import token_urlsafe

from odoo.tests import HttpCase, new_test_user, tagged

ENGLISH = "en_US"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestLoginLanguage(HttpCase):
    """The sign-in page reads in the language of its address, as the sign-up page does (SH-08)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(VIETNAMESE)

    def test_the_sign_in_page_reads_in_the_language_of_its_address(self):
        english = self.url_open("/web/login")
        vietnamese = self.url_open("/vi/web/login")

        self.assertEqual(vietnamese.status_code, 200)
        self.assertIn("Đăng nhập", vietnamese.text)
        self.assertNotIn("Đăng nhập", english.text)

    def test_the_portal_reads_in_the_language_of_the_person_who_signs_in(self):
        password = token_urlsafe(16)
        user = new_test_user(
            self.env, "login.portal.language", password=password, lang=VIETNAMESE, groups="base.group_portal"
        )
        # The sign-in page read in English leaves the browser on English.
        page = self.url_open("/web/login")
        self.assertEqual(self.opener.cookies.get("frontend_lang"), ENGLISH)
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        if token is None:
            self.fail("The sign-in page has no form token.")

        self.url_open("/web/login", data={"login": user.login, "password": password, "csrf_token": token.group(1)})
        portal = self.url_open("/my")

        self.assertEqual(self.opener.cookies.get("frontend_lang"), VIETNAMESE)
        self.assertRegex(portal.text, r'<html[^>]* lang="vi-VN"')

    def test_a_person_signs_in_from_the_vietnamese_page(self):
        password = token_urlsafe(16)
        user = new_test_user(self.env, "login.language", password=password, lang=ENGLISH)
        page = self.url_open("/vi/web/login")
        token = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        if token is None:
            self.fail("The sign-in page has no form token.")

        response = self.url_open(
            "/vi/web/login", data={"login": user.login, "password": password, "csrf_token": token.group(1)}
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("/web/login", response.url)
