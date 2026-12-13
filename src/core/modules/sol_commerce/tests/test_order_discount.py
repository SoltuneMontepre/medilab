from datetime import timedelta

from lxml import etree

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tests.form import O2MProxy

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER, MODEL_SALE_ORDER_DISCOUNT
from odoo.addons.sol_commerce.constants.xml_ids import DISCOUNT_PRODUCT, LINE_DISCOUNT_GROUP
from odoo.addons.sol_laboratory.constants.models import MODEL_PERMISSION
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

LINES = "//page[@name='order_lines']/field[@name='product_line_ids']"
DISCOUNT_BUTTON = "//div[@name='so_button_below_order_lines']/button[@name='action_open_discount_wizard']"


@tagged("post_install", "-at_install")
class TestOrderDiscount(OrderCase):
    """Sales give a percentage discount on a line or on the whole quotation before sending it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # The order form also lists the order's support requests.
        cls.sales_person.permission_ids |= cls.env[MODEL_PERMISSION].search([("code", "=", "support.request.read.all")])

    def discount(self, order, kind, percentage):
        wizard = (
            self.env[MODEL_SALE_ORDER_DISCOUNT]
            .with_user(self.sales)
            .with_context(active_id=order.id)
            .create({"discount_type": kind, "discount_percentage": percentage})
        )
        return wizard.action_apply_discount()

    def form_arch(self, user):
        return etree.fromstring(self.env[MODEL_SALE_ORDER].with_user(user).get_view(view_type="form")["arch"])

    def test_sales_hold_the_line_discount(self):
        self.assertTrue(self.sales.has_group(LINE_DISCOUNT_GROUP))

    def test_the_order_form_shows_sales_the_discount_button_and_no_discount_column(self):
        arch = self.form_arch(self.sales)
        columns = arch.xpath(f"{LINES}/list/field[@name='discount']")
        buttons = arch.xpath(f"{DISCOUNT_BUTTON}[not(@disabled)]")
        assert isinstance(columns, list)
        assert isinstance(buttons, list)

        self.assertTrue(all(assert_instance(column, etree._Element).get("column_invisible") for column in columns))
        self.assertEqual(len(buttons), 1)

    def test_the_discount_button_shows_until_the_quotation_is_sent(self):
        arch = self.form_arch(self.sales)
        buttons = arch.xpath(f"{DISCOUNT_BUTTON}[not(@disabled)]")
        assert isinstance(buttons, list)
        button = buttons[0]
        assert isinstance(button, etree._Element)

        self.assertEqual(button.get("invisible"), "not id or locked or state != 'draft' or not order_can_edit")

    def test_a_salesperson_gives_a_line_a_discount(self):
        order = self.make_quotable_order()
        order.expected_collection_date = fields.Date.today()
        with (
            Form(order.with_user(self.sales)) as form,
            assert_instance(form.product_line_ids, O2MProxy).edit(0) as line,
        ):
            line.discount = 10

        self.assertEqual(order.order_line.discount, 10)
        self.assertEqual(order.amount_untaxed, self.lead_product.list_price * 0.9)

    def test_a_salesperson_gives_every_line_the_same_discount(self):
        order = self.make_quotable_order([(self.lead_product, 1), (self.package_product, 1)])

        self.discount(order, "sol_discount", 0.15)

        self.assertEqual(order._catalog_lines().mapped("discount"), [15, 15])

    def test_a_salesperson_gives_the_whole_quotation_a_discount_line(self):
        order = self.make_quotable_order([(self.lead_product, 2)])
        before = order.amount_untaxed

        self.discount(order, "so_discount", 0.1)

        line = order.order_line.filtered(lambda line: line.product_id == self.env.ref(DISCOUNT_PRODUCT))
        self.assertEqual(len(line), 1)
        self.assertEqual(line.price_subtotal, -before * 0.1)
        self.assertEqual(order.amount_untaxed, before * 0.9)
        self.assertEqual(order._catalog_lines().mapped("discount"), [0])

    def test_a_discount_on_every_line_leaves_the_discount_line_and_down_payments_alone(self):
        order = self.make_quotable_order([(self.lead_product, 2)])
        self.discount(order, "so_discount", 0.1)
        down_payment = self.env["sale.order.line"].create(
            {"order_id": order.id, "name": "Advance", "price_unit": 1000, "product_uom_qty": 0, "is_downpayment": True}
        )

        self.discount(order, "sol_discount", 0.2)

        self.assertEqual(order._catalog_lines().mapped("discount"), [20])
        self.assertEqual(order._discount_lines().discount, 0)
        self.assertEqual(down_payment.discount, 0)

    def test_a_quotation_with_a_discount_line_is_sent_and_confirmed(self):
        order = self.make_quotable_order()
        self.discount(order, "so_discount", 0.1)

        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        order.with_user(self.sales).action_confirm_order()

        self.assertEqual(order._latest_quotation().amount_total, order.amount_total)
        self.assertEqual(order.order_status, "confirmed")

    def start_price_period(self, price):
        """The parameter's catalog price changes to the given one from yesterday."""
        yesterday = fields.Date.context_today(self.lead_price) - timedelta(days=1)
        self.lead_price.period_ids.valid_until = yesterday - timedelta(days=1)
        self.lead_price.period_ids = [Command.create({"list_price": price, "valid_from": yesterday})]

    def test_a_first_send_at_new_prices_calculates_the_discount_line_again(self):
        order = self.make_quotable_order()
        order.date_order = fields.Datetime.now() - timedelta(days=10)
        self.start_price_period(160000)
        self.discount(order, "so_discount", 0.05)
        self.assertEqual(order._discount_lines().price_subtotal, -7500)

        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(order._catalog_lines().price_unit, 160000)
        self.assertEqual(order._discount_lines().price_subtotal, -8000)
        self.assertEqual(order.amount_untaxed, 152000)
        self.assertEqual(order._latest_quotation().amount_total, order.amount_total)

    def test_each_discount_line_keeps_its_own_percentage_at_new_prices(self):
        order = self.make_quotable_order()
        order.date_order = fields.Datetime.now() - timedelta(days=10)
        self.start_price_period(160000)
        self.discount(order, "so_discount", 0.05)
        self.discount(order, "so_discount", 0.1)

        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(sorted(order._discount_lines().mapped("price_subtotal")), [-16000, -8000])

    def test_a_price_set_by_hand_keeps_its_discount_line_on_the_first_send(self):
        order = self.make_quotable_order()
        order.date_order = fields.Datetime.now() - timedelta(days=10)
        order._catalog_lines().price_unit = 100000
        self.start_price_period(160000)
        self.discount(order, "so_discount", 0.05)
        line = order._discount_lines()

        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(order._discount_lines(), line)
        self.assertEqual(line.price_subtotal, -5000)

    def test_only_percentage_discounts_are_offered(self):
        kinds = self.env[MODEL_SALE_ORDER_DISCOUNT]._fields["discount_type"].get_values(self.env)

        self.assertEqual(sorted(kinds), ["so_discount", "sol_discount"])

    def test_a_sent_quotation_takes_no_discount(self):
        order = self.sent_order()

        with self.assertRaises(UserError):
            self.discount(order, "sol_discount", 0.1)
        self.assertEqual(order._catalog_lines().mapped("discount"), [0])
