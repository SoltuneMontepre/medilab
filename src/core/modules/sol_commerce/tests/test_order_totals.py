from typing import cast

from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER_DISCOUNT


@tagged("post_install", "-at_install")
class TestOrderTotals(OrderCase):
    def labels(self, order, lang):
        order = order.with_context(lang=lang)
        return [line["label"] for group in order.extra_total_fields for line in group["lines"]]

    def test_the_discount_total_is_labelled_in_the_user_language(self):
        self.env["res.lang"]._activate_lang("vi_VN")
        order = self.make_order([(self.lead_product, 2)])
        order._catalog_lines().write({"discount": 10})

        self.assertEqual(self.labels(order, "vi_VN"), ["Tổng ưu đãi"])
        self.assertEqual(self.labels(order, "en_US"), ["Total Advantage"])

    def test_the_discount_total_matches_the_untaxed_discounts(self):
        order = self.make_order([(self.lead_product, 2), (self.package_product, 1)])
        order._catalog_lines()[:1].write({"discount": 10})
        self.env[MODEL_SALE_ORDER_DISCOUNT].with_context(active_id=order.id).create(
            {"discount_type": "so_discount", "discount_percentage": 0.1}
        ).action_apply_discount()
        line_discounts = sum(
            line.price_unit * line.product_uom_qty - line.price_subtotal for line in order._catalog_lines()
        )

        groups = cast("list[dict]", order.extra_total_fields)
        values = [line["value"] for group in groups for line in group["lines"]]

        self.assertTrue(order.amount_tax)
        self.assertEqual(len(values), 1)
        self.assertAlmostEqual(values[0], line_discounts - order._discount_lines().price_subtotal)

    def test_an_order_without_a_discount_has_no_discount_total(self):
        order = self.make_order([(self.lead_product, 2)])

        self.assertEqual(self.labels(order, "en_US"), [])
