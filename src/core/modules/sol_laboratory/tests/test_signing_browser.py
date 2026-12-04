from odoo.tests import BaseCase, tagged

from odoo.addons.sol_laboratory.services.signing_browser import MAX_USER_AGENT_LENGTH, browser_name, request_browser

CHROME_ON_WINDOWS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
SAFARI_ON_IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 "
    "Mobile/15E148 Safari/604.1"
)


@tagged("post_install", "-at_install")
class TestSigningBrowser(BaseCase):
    def test_a_browser_is_named_with_its_version_and_platform(self):
        self.assertEqual(browser_name(CHROME_ON_WINDOWS), "Chrome 131.0.0.0 (Windows)")
        self.assertEqual(browser_name(SAFARI_ON_IPHONE), "Safari 18.1 (iPhone)")

    def test_an_unknown_client_is_kept_as_it_names_itself(self):
        self.assertEqual(browser_name("curl/8.5.0"), "curl/8.5.0")
        self.assertEqual(len(browser_name("x" * 1000) or ""), MAX_USER_AGENT_LENGTH)

    def test_no_browser_without_a_user_agent_or_a_request(self):
        self.assertFalse(browser_name(""))
        self.assertFalse(browser_name(None))
        self.assertFalse(request_browser())
