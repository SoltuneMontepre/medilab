from urllib.parse import urlsplit

from odoo.tests import tagged

from .portal_case import PortalCase


@tagged("post_install", "-at_install")
class TestCartPage(PortalCase):
    """A cart line is removed or its quantity stepped in one click, and a saved draft is confirmed."""

    def setUp(self):
        super().setUp()
        self.cart = self.make_order([(self.lead_product, 2), (self.package_product, 1)])
        self.line = self.cart._catalog_lines().filtered(
            lambda line: line.product_id == self.lead_product.product_variant_id
        )

    def line_buttons(self):
        row = self.find(
            self.tree("/cart"), f"//li[.//form[@action='/cart/line']/input[@name='line_id'][@value='{self.line.id}']]"
        )
        self.assertEqual(len(row), 1)
        forms = self.find(row[0], ".//form[@action='/cart/line']")
        self.assertEqual(len(forms), 1)
        return {button.get("value"): button for button in self.find(forms[0], ".//button[@name='quantity']")}

    def test_each_line_offers_remove_and_one_step_quantity_buttons(self):
        buttons = self.line_buttons()

        self.assertEqual(set(buttons), {"0", "1", "3"})
        self.assertIn("Remove", buttons["0"].text_content())

    def test_removing_a_line_updates_the_total(self):
        line_id = self.line.id

        response = self.post("/cart/line", "/cart", line_id=line_id, quantity="0")

        self.assertEqual(response.status_code, 303)
        self.assertFalse(self.line.exists())
        self.assertEqual(self.cart.catalog_total, self.package.list_price)
        self.assertNotIn(f'name="line_id" value="{line_id}"', self.page("/cart"))

    def test_saving_a_draft_confirms_it_and_leads_to_the_order_history(self):
        response = self.post("/cart/save", "/cart")

        self.assertEqual(response.status_code, 303)
        location = urlsplit(response.headers["Location"])
        self.assertEqual(location.path, "/orders")
        text = self.page(f"{location.path}?{location.query}")
        self.assertIn("Your draft is saved", text)
        self.assertIn(self.cart.name, text)

    def test_the_cart_asks_for_no_sample_type_or_way_of_testing(self):
        text = self.page("/cart")

        self.assertNotIn("Sample type", text)
        self.assertNotIn(self.pair.display_name, text)

    def test_the_cart_lists_the_samples_to_hand_over(self):
        self.cart.order_line.sample_type_id = self.sample_type

        section = self.find(self.tree("/cart"), "//section[contains(@class, 'o_medilab_samples_to_hand_over')]")

        self.assertEqual(len(section), 1)
        text = section[0].text_content()
        self.assertIn("Samples to hand over", text)
        self.assertIn(f"Sample 1: {self.sample_type.name}", text)
        self.assertIn(f"Sample 2: {self.sample_type.name}", text)
        self.assertNotIn("Sample 3", text)

    def test_the_cart_without_a_sample_type_lists_no_samples_to_hand_over(self):
        self.assertFalse(self.find(self.tree("/cart"), "//section[contains(@class, 'o_medilab_samples_to_hand_over')]"))

    def test_adding_an_item_on_several_sample_types_needs_the_choice(self):
        other = self.env["medilab.sample.type"].create({"name": "Surface water", "code": "LM-CART-PAGE"})
        self.offer(self.parameter, other)
        self.accredit(self.method, self.parameter, other)
        self.cart.order_line.unlink()

        refused = self.post("/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id, quantity="1")
        self.assertFalse(self.cart.order_line)
        self.assertEqual(urlsplit(refused.headers["Location"]).path, "/catalog")

        accepted = self.post(
            "/catalog/add", "/catalog", product_tmpl_id=self.lead_product.id, quantity="1", sample_type_id=other.id
        )
        self.assertEqual(urlsplit(accepted.headers["Location"]).path, "/cart")
        self.assertEqual(self.cart._catalog_lines().sample_type_id, other)
