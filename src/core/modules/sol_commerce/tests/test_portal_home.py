from urllib.parse import urlsplit

from odoo.tests import tagged

from .portal_case import PortalCase

CARDS = "//a[contains(@class, 'o_medilab_home_card')]"
SETTINGS = "//div[contains(@class, 'o_medilab_portal_home')]//a[contains(@class, 'list-group-item')]"


@tagged("post_install", "-at_install")
class TestPortalHome(PortalCase):
    """The portal home and Odoo's order addresses lead to MediLab's order history and order pages."""

    def test_the_home_offers_the_order_history_instead_of_odoo_order_cards(self):
        self.make_order([(self.lead_product, 1)], status="submitted")

        text = self.page("/my")

        self.assertIn('href="/orders"', text)
        self.assertNotIn('href="/my/orders"', text)
        self.assertNotIn('href="/my/quotes"', text)

    def test_the_order_card_counts_the_customer_orders_when_the_page_is_drawn(self):
        self.make_order([(self.lead_product, 1)], status="submitted")

        tree = self.tree("/my")

        self.assertEqual(
            self.texts(tree, f"{CARDS}[@href='/orders']//*[contains(@class, 'o_medilab_home_count')]/text()"), ["1"]
        )
        self.assertFalse(
            self.find(tree, "//*[contains(@class, 'o_portal_doc_spinner') or contains(@class, 'o_portal_my_home')]")
        )

    def test_a_customer_sees_the_orders_and_support_before_any_document(self):
        self.assertEqual(self.texts(self.tree("/my"), f"{CARDS}/@href"), ["/orders", "/support"])

    def test_the_settings_are_links_of_the_profile_and_not_cards(self):
        tree = self.tree("/my")

        self.assertEqual(
            self.texts(tree, f"{SETTINGS}/@href"),
            ["/my/account", "/my/addresses", "/my/security", "/my/notifications"],
        )
        self.assertNotIn("/my/security", self.texts(tree, f"{CARDS}/@href"))

    def test_odoo_order_pages_lead_to_the_medilab_pages(self):
        order = self.make_order([(self.lead_product, 1)], status="submitted")

        for path, target in (
            ("/my/orders", "/orders"),
            ("/my/quotes", "/orders"),
            (f"/my/orders/{order.id}", f"/orders/{order.id}"),
        ):
            response = self.url_open(path, allow_redirects=False)
            self.assertIn(response.status_code, (301, 302, 303), path)
            self.assertEqual(urlsplit(response.headers["Location"]).path, target, path)

    def test_an_order_links_to_its_medilab_page(self):
        order = self.make_order([(self.lead_product, 1)], status="submitted")

        self.assertEqual(order.access_url, f"/orders/{order.id}")
