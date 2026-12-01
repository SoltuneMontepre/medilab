from secrets import token_urlsafe

from lxml import html

from odoo.tests import HttpCase, tagged

from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.dispatch_case import DispatchCase

NAVIGATION = "//ul[contains(@class, 'o_medilab_portal_navigation')]//a/@href"
CARDS = "//a[contains(@class, 'o_medilab_home_card')]"
DISPATCH_CARD = f"{CARDS}[@href='/my/dispatches']"


@tagged("post_install", "-at_install")
class TestPortalHomeSubcontractor(HttpCase, DispatchCase):
    """A subcontractor's person reaches the dispatches from the header and the portal home."""

    def setUp(self):
        super().setUp()
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        self.northern_user.password = secret
        self.authenticate(self.northern_user.login, secret)

    def home(self):
        response = self.url_open("/my")
        self.assertEqual(response.status_code, 200)
        return assert_instance(html.fromstring(response.text), html.HtmlElement)

    def texts(self, path):
        found = self.home().xpath(path)
        if not isinstance(found, list):
            self.fail(f"{path} matches no values.")
        return [str(value) for value in found]

    def count(self):
        return [
            value.strip()
            for value in self.texts(f"{DISPATCH_CARD}//*[contains(@class, 'o_medilab_home_count')]/text()")
        ]

    def card_text(self):
        return " ".join(self.texts(f"{DISPATCH_CARD}//text()")).split()

    def test_the_header_offers_the_dispatches_and_the_account(self):
        self.assertEqual(self.texts(NAVIGATION), ["/my/dispatches", "/my/account"])

    def test_the_home_counts_the_dispatches_and_those_awaiting_receipt(self):
        dispatch = self.send_dispatch(self.outsource())

        self.assertEqual(self.count(), ["1"])
        self.assertIn("1 awaiting receipt", " ".join(self.card_text()))

        dispatch.action_receive()
        self.assertEqual(self.count(), ["1"])
        self.assertNotIn("awaiting", self.card_text())

    def test_the_home_shows_the_dispatches_before_the_first_one_and_no_customer_card(self):
        self.assertEqual(self.texts(f"{CARDS}/@href"), ["/my/dispatches"])
