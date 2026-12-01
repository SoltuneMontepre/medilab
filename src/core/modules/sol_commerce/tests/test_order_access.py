from datetime import date, timedelta

from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import new_test_user, tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_PRODUCT_TEMPLATE, MODEL_SALE_ORDER, MODEL_SALE_REPORT


@tagged("post_install", "-at_install")
class TestOrderAccess(OrderCase):
    def test_claim_is_once_and_the_queue_is_oldest_first(self):
        older = self.make_order([(self.lead_product, 1)], status="submitted")
        newer = self.make_order([(self.package_product, 1)], status="submitted")
        older.submitted_at = "2026-01-01 08:00:00"
        newer.submitted_at = "2026-01-02 08:00:00"
        orders = self.env[MODEL_SALE_ORDER]

        queued = orders.with_user(self.other_sales).search(
            [("id", "in", (older | newer).ids)], order="submitted_at, id"
        )
        self.assertEqual(list(queued), [older, newer])

        older.with_user(self.sales).action_claim()
        with self.assertRaises(UserError):
            older.with_user(self.sales).action_claim()
        with self.assertRaises(AccessError):
            older.with_user(self.other_sales).read(["name"])

        self.assertFalse(orders.with_user(self.other_sales).search([("id", "=", older.id)]))
        self.assertEqual(older.with_user(self.head).user_id, self.sales)
        self.assertIn(newer, orders.with_user(self.other_sales).search([("order_status", "=", "submitted")]))

    def test_a_draft_is_not_in_the_queue(self):
        draft = self.make_order([(self.lead_product, 1)])

        self.assertFalse(self.env[MODEL_SALE_ORDER].with_user(self.sales).search([("id", "=", draft.id)]))
        self.assertEqual(draft.with_user(self.head).order_status, "draft")

    def test_a_salesperson_opens_an_order_taken_over_from_another(self):
        # An invoice keeps the salesperson who sold it, whom the one taking the order over cannot read.
        paid = self.make_confirmed_order()
        unpaid = self.sent_order()
        self.env["account.payment"]._create_request_payment(unpaid.payment_request_id, 1_000, "cash")
        (paid | unpaid).write({"user_id": self.other_sales.id})
        self.env.invalidate_all()
        orders = self.env[MODEL_SALE_ORDER].with_user(self.other_sales)
        form_fields = orders.get_views([(False, "form")])["models"][MODEL_SALE_ORDER]["fields"]

        def opened(order):
            [values] = orders.browse(order.id).web_read({name: {} for name in form_fields})
            return values

        self.assertFalse(paid.invoice_ids.with_user(self.other_sales).has_access("read"))
        figures = ("invoice_count", "payment_status", "pending_amount")
        self.assertEqual([opened(paid)[name] for name in figures], [1, "paid", 0])
        self.assertEqual([opened(unpaid)[name] for name in figures], [0, "not_paid", 1_000])

    def test_only_the_billing_group_opens_the_invoices_from_an_order(self):
        orders = self.env[MODEL_SALE_ORDER]
        invoicing = new_test_user(
            self.env, login="order.invoicing", groups="base.group_user,account.group_account_invoice"
        )

        def invoices_buttons(user):
            arch = etree.fromstring(orders.with_user(user).get_view(view_type="form")["arch"])
            return arch.xpath("//button[@name='action_view_invoice']")

        self.assertFalse(invoices_buttons(self.sales))
        self.assertFalse(invoices_buttons(self.head))
        self.assertTrue(invoices_buttons(invoicing))

    def test_the_laboratory_answers_stay_read_only_on_an_order_sales_may_edit(self):
        arch = etree.fromstring(self.env[MODEL_SALE_ORDER].with_user(self.sales).get_view(view_type="form")["arch"])

        def readonly(name):
            # The form's own field, not the invisible copy the view adds for a condition that reads it.
            node = next(
                node for node in arch.iter("field") if node.get("name") == name and node.get("invisible") != "True"
            )
            return node.get("readonly") or ""

        for name in ("can_perform_reason", "in_time_reason", "turnaround_missing", "unmarked_tests"):
            self.assertNotIn("order_can_edit", readonly(name), name)
        self.assertIn("order_can_edit", readonly("requested_date"))

    def test_a_salesperson_analyses_only_their_own_orders(self):
        mine = self.make_confirmed_order()
        theirs = self.make_confirmed_order()
        theirs.user_id = self.other_sales
        self.env.flush_all()
        names = (mine | theirs).mapped("name")
        reports = self.env[MODEL_SALE_REPORT]

        def analysed(user):
            return {name for [name] in reports.with_user(user)._read_group([("name", "in", names)], ["name"])}

        self.assertEqual(analysed(self.sales), {mine.name})
        self.assertEqual(analysed(self.other_sales), {theirs.name})
        self.assertEqual(analysed(self.head), set(names))
        for user in (self.sales, self.other_sales):
            dashboard = self.env[MODEL_SALE_ORDER].with_user(user).retrieve_sale_dashboard(30)
            self.assertEqual(dashboard["orders"]["total"], 1)

    def test_sales_creates_an_order_for_a_customer(self):
        order = (
            self.env[MODEL_SALE_ORDER]
            .with_user(self.sales)
            .with_context(medilab_sales_order=True)
            .create(
                {
                    "partner_id": self.contact.id,
                    "customer_id": self.customer.id,
                    "order_line": [
                        Command.create({"product_id": self.lead_product.product_variant_ids.id, "product_uom_qty": 1})
                    ],
                }
            )
        )

        self.assertEqual((order.source, order.order_status, order.user_id), ("sales", "claimed", self.sales))
        self.assertEqual(order.order_line.price_unit, self.lead_product.list_price)

    def test_a_new_order_keeps_its_salesperson_when_the_contact_is_chosen(self):
        orders = self.env[MODEL_SALE_ORDER].with_user(self.sales)

        on_screen = orders.with_context(medilab_sales_order=True).new({"partner_id": self.contact.id})
        elsewhere = orders.new({"partner_id": self.contact.id})

        self.assertEqual(on_screen.user_id, self.sales)
        self.assertFalse(elsewhere.user_id)

    def test_order_editors_can_remove_whole_lines_from_editable_orders_only(self):
        order = self.make_order(
            [(self.lead_product, 1), (self.package_product, 1)],
            status="claimed",
            user_id=self.sales.id,
        )
        lead = order._catalog_lines().filtered(lambda line: line.product_id.product_tmpl_id == self.lead_product)
        package = order._catalog_lines() - lead
        parts = package.linked_line_ids

        with self.assertRaises(AccessError):
            lead.with_user(self.other_sales).unlink()
        with self.assertRaisesRegex(UserError, "ordered as a whole"):
            parts[:1].with_user(self.sales).unlink()

        package.with_user(self.sales).unlink()
        self.assertFalse((package | parts).exists())

        lead.with_user(self.head).unlink()
        self.assertFalse(order.order_line)

    def test_sales_create_an_unassigned_order_with_a_package_expanded_on_the_form(self):
        cadmium_product = self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.other.id)], limit=1)
        package = {"product_id": self.package_product.product_variant_id.id, "virtual_id": "medilab_pkg_access"}
        parts = [
            {"product_id": product.product_variant_id.id, "linked_virtual_id": "medilab_pkg_access", "price_unit": 0.0}
            for product in (self.lead_product, cadmium_product)
        ]

        # The order form sends no salesperson and the parameter lines it expanded under their package.
        order = (
            self.env[MODEL_SALE_ORDER]
            .with_user(self.sales)
            .with_context(medilab_sales_order=True)
            .create(
                {
                    "customer_id": self.customer.id,
                    "partner_id": self.contact.id,
                    "user_id": False,
                    "expected_collection_date": date.today() + timedelta(days=1),
                    "order_line": [
                        Command.create({**vals, "sample_type_id": self.sample_type.id}) for vals in [package, *parts]
                    ],
                }
            )
        )

        order = order.sudo()
        package_line = order._catalog_lines()
        self.assertEqual(len(order.order_line), 3)
        self.assertEqual(len(package_line.linked_line_ids), 2)
        self.assertEqual(package_line.linked_line_ids.sample_type_id, self.sample_type)
