from odoo.tests import tagged

from odoo.addons.sol_laboratory.tests.english_visitor import EnglishVisitor


@tagged("post_install", "-at_install")
class TestCatalogPage(EnglishVisitor):
    """A visitor can open the catalog without signing in."""

    def test_visitor_opens_the_catalog(self):
        response = self.url_open("/catalog")

        self.assertEqual(response.status_code, 200)
        self.assertIn("<title>Catalog</title>", response.text)
        self.assertIn("Cart", response.text)

    def test_catalog_never_shows_an_error_from_the_address(self):
        response = self.url_open("/catalog?error=Pay to another account")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Pay to another account", response.text)
