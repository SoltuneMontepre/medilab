from datetime import date, timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged
from odoo.tests.form import M2MProxy, O2MProxy

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_PRODUCT_TEMPLATE, MODEL_SALE_ORDER
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TYPE
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestOrderSamples(OrderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cadmium_product = cls.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", cls.other.id)], limit=1)

    def package_line(self, order):
        return order._catalog_lines().filtered(lambda line: line.product_id.product_tmpl_id == self.package_product)

    def test_package_adds_one_free_line_for_each_parameter(self):
        order = self.make_order([(self.package_product, 2)])
        line = self.package_line(order)

        self.assertEqual(line.linked_line_ids.product_id.product_tmpl_id.parameter_id, self.parameter | self.other)
        self.assertEqual(line.linked_line_ids.mapped("price_unit"), [0.0, 0.0])
        self.assertEqual(line.linked_line_ids.mapped("product_uom_qty"), [2.0, 2.0])
        self.assertEqual(order._catalog_lines(), line)
        self.assertEqual(order.catalog_total, self.package.list_price * 2)

    def test_removing_the_package_removes_its_parameters(self):
        order = self.make_order([(self.package_product, 1), (self.lead_product, 1)])
        parts = self.package_line(order).linked_line_ids

        self.package_line(order).unlink()

        self.assertFalse(parts.exists())
        self.assertEqual(len(order.order_line), 1)

    def test_package_quantity_and_sample_reach_its_parameters(self):
        order = self.make_order([(self.package_product, 1)])
        line = self.package_line(order)

        line.product_uom_qty = 3
        line.sample_id = self.make_sample(order)

        self.assertEqual(line.linked_line_ids.mapped("product_uom_qty"), [3.0, 3.0])
        self.assertEqual(line.linked_line_ids.sample_id, line.sample_id)
        self.assertEqual(line.linked_line_ids.mapped("price_unit"), [0.0, 0.0])

    def test_adding_a_package_to_the_cart_adds_its_parameters(self):
        order = self.make_order([])

        order.add_catalog_product(self.package_product, 1)

        self.assertEqual(len(order.order_line), 3)
        self.assertEqual(order.catalog_total, self.package.list_price)

    def test_an_item_added_to_the_cart_starts_on_a_sample_type_and_shows_its_expected_samples(self):
        order = self.make_order([])

        order.add_catalog_product(self.lead_product, 1)
        line = order._catalog_lines()

        self.assertTrue(line.sample_type_id)
        self.assertTrue(line.parameter_method_id)
        self.assertTrue(order._expected_sampling())

    def test_a_second_item_follows_the_sample_type_the_cart_already_uses(self):
        order = self.make_order([])
        order.add_catalog_product(self.lead_product, 1)
        chosen = order._catalog_lines().sample_type_id

        order.add_catalog_product(self.package_product, 1)

        self.assertEqual(order._catalog_lines().sample_type_id, chosen)
        self.assertEqual(self.package_line(order).linked_line_ids.sample_type_id, chosen)

    def sample_order(self, lines):
        """A draft order whose lines are all on the sample type, with the samples its quantities need."""
        order = self.make_order(lines)
        order.order_line.sample_type_id = self.sample_type
        order._assign_samples()
        return order

    def test_an_order_has_as_many_samples_of_a_type_as_the_largest_quantity_on_it(self):
        order = self.sample_order([(self.lead_product, 2), (self.cadmium_product, 1)])

        first, second = order.sample_ids.sorted("sequence")

        self.assertEqual(len(order.sample_ids), 2)
        self.assertEqual(first._tested_lines(), order._catalog_lines())
        lead = order._catalog_lines().filtered(lambda line: line.product_id.product_tmpl_id == self.lead_product)
        self.assertEqual(second._tested_lines(), lead)
        self.assertEqual((first._position(), second._position()), (1, 2))
        self.assertEqual(order._catalog_lines().sample_id, first)

    def test_a_sample_names_the_parameters_and_packages_tested_on_it(self):
        order = self.sample_order([(self.lead_product, 2), (self.cadmium_product, 1)])

        first, second = order.sample_ids.sorted("sequence")

        summary = assert_instance(first.tested_summary, str)
        self.assertIn(self.lead_product.display_name, summary)
        self.assertIn(self.cadmium_product.display_name, summary)
        self.assertEqual(second.tested_summary, self.lead_product.display_name)

    def test_lowering_a_quantity_removes_the_surplus_sample_and_raising_it_adds_one(self):
        order = self.sample_order([(self.lead_product, 3)])
        kept = order.sample_ids.sorted("sequence")[:2]
        self.assertEqual(len(order.sample_ids), 3)

        order._catalog_lines().product_uom_qty = 2
        order._assign_samples()

        self.assertEqual(order.sample_ids, kept)

        order._catalog_lines().product_uom_qty = 3
        order._assign_samples()

        self.assertEqual(len(order.sample_ids), 3)
        self.assertEqual(order.sample_ids & kept, kept)

    def test_a_package_is_tested_on_as_many_samples_as_it_is_ordered(self):
        order = self.sample_order([(self.package_product, 2)])

        self.assertEqual(len(order.sample_ids), 2)
        self.assertEqual(
            [sample._tested_lines() for sample in order.sample_ids.sorted("sequence")], [self.package_line(order)] * 2
        )

    def test_feasibility_counts_one_item_for_each_sample_and_way(self):
        order = self.sample_order([(self.lead_product, 2), (self.cadmium_product, 1)])

        items = order._test_items()

        self.assertEqual(len(items), 3)
        self.assertEqual({key for key, _way, _type in items}, {(self.sample_type.id, 1), (self.sample_type.id, 2)})
        self.assertEqual(len([item for item in items if item[0][1] == 2]), 1)

        package = self.sample_order([(self.package_product, 2)])

        self.assertEqual(len(package._test_items()), 4)

    def test_a_sample_type_without_lines_loses_its_samples(self):
        order = self.sample_order([(self.lead_product, 2)])

        order._catalog_lines().sample_type_id = False
        order._assign_samples()

        self.assertFalse(order.sample_ids)

    def test_a_line_cannot_use_a_sample_of_another_order(self):
        order = self.make_order([(self.lead_product, 1)])
        other = self.make_order([(self.lead_product, 1)])

        with self.assertRaises(ValidationError):
            order._catalog_lines().sample_id = self.make_sample(other)

    def test_sending_gives_each_ordered_object_a_sample_of_the_sample_type(self):
        order = self.make_order(
            [(self.lead_product, 2), (self.cadmium_product, 1)],
            status="claimed",
            user_id=self.sales.id,
            advance_method="cash",
            advance_mode="full",
        )
        lines = order._catalog_lines()
        lines.sample_type_id = self.sample_type
        self.assertFalse(lines.sample_id)
        self.set_drop_off(order)

        order.with_user(self.sales).action_send_quotation()

        self.assertEqual(len(order.sample_ids), 2)
        self.assertEqual(order.sample_ids.sample_type_id, self.sample_type)
        self.assertEqual(order.sample_ids.mapped("customer_sample_name"), [self.sample_type.name] * 2)
        self.assertEqual(lines.sample_id, order.sample_ids.sorted("sequence")[0])
        self.assertFalse(any(order.sample_ids.mapped("physical_state")))

    def test_a_line_without_a_sample_type_keeps_the_quotation_from_being_sent(self):
        order = self.make_order(
            [(self.lead_product, 1)],
            status="claimed",
            user_id=self.sales.id,
            advance_method="cash",
            advance_mode="full",
        )
        order._catalog_lines().sample_type_id = False

        with self.assertRaisesRegex(UserError, "Choose a sample type"):
            order.with_user(self.sales).action_send_quotation()

    def test_order_line_offers_only_sample_types_supported_by_every_parameter(self):
        surface_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water", "code": "LM-SURF"})
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-CAB"})
        self.offer(self.parameter, surface_water)
        cadmium_product = self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.other.id)], limit=1)

        order = self.make_order([(self.lead_product, 1), (self.package_product, 1), (cadmium_product, 1)])
        lead = order._catalog_lines().filtered(lambda line: line.product_id.product_tmpl_id == self.lead_product)
        package = self.package_line(order)
        cadmium = order._catalog_lines() - lead - package

        self.assertEqual(lead.offered_sample_type_ids, self.sample_type | surface_water)
        self.assertEqual(package.offered_sample_type_ids, self.sample_type)
        self.assertEqual(cadmium.offered_sample_type_ids, self.sample_type)
        self.assertNotIn(cabbage, lead.offered_sample_type_ids)

    def test_selecting_a_package_on_the_form_expands_its_parameters_without_duplicating_on_save(self):
        surface_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water", "code": "LM-FORM-SURF"})
        self.offer(self.parameter, surface_water)
        # The form helper loads every one-to-many's view, support requests included, which Sales cannot read.
        with Form(self.env[MODEL_SALE_ORDER].with_context(medilab_sales_order=True)) as form:
            form.customer_id = self.customer
            form.expected_collection_date = date.today() + timedelta(days=1)
            lines = assert_instance(form.product_line_ids, O2MProxy)
            with lines.new() as line:
                line.product_template_id = self.lead_product
                line.sample_type_id = surface_water
            with lines.edit(0) as line:
                # Switching to the package drops surface_water (unsupported by Cadmium) and fills the sole common type.
                line.product_template_id = self.package_product
            self.assertEqual(len(lines), 3)
            order = form.save()

        self.assertEqual(len(order.order_line), 3)
        package = self.package_line(order)
        self.assertEqual(package.sample_type_id, self.sample_type)
        self.assertEqual(package.linked_line_ids.sample_type_id, self.sample_type)
        self.assertFalse(package.linked_line_ids.tax_ids)
        self.assertEqual(order.quoted_line_ids, package)

    def test_parameter_choices_follow_the_chosen_sample_type(self):
        surface_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water", "code": "LM-PICK-SURF"})
        self.offer(self.parameter, surface_water)
        cadmium_product = self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.other.id)], limit=1)
        products = self.env[MODEL_PRODUCT_TEMPLATE]

        on_surface_water = products.search([("orderable_sample_type_ids", "in", [surface_water.id])])
        on_bottled_water = products.search([("orderable_sample_type_ids", "in", [self.sample_type.id])])

        self.assertIn(self.lead_product, on_surface_water)
        # Cadmium is not offered on surface water, so neither is the package that includes it.
        self.assertNotIn(cadmium_product, on_surface_water)
        self.assertNotIn(self.package_product, on_surface_water)
        self.assertLessEqual(self.lead_product | cadmium_product | self.package_product, on_bottled_water)

    def test_sample_type_can_be_chosen_before_the_parameter(self):
        surface_water = self.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water", "code": "LM-FIRST-SURF"})
        self.offer(self.parameter, surface_water)
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-FIRST-CAB"})
        self.offer(self.other, cabbage)
        # The form helper loads every one-to-many's view, support requests included, which Sales cannot read.
        with Form(self.env[MODEL_SALE_ORDER].with_context(medilab_sales_order=True)) as form:
            form.customer_id = self.customer
            form.expected_collection_date = date.today() + timedelta(days=1)
            lines = assert_instance(form.product_line_ids, O2MProxy)
            with lines.new() as line:
                offered = assert_instance(line.offered_sample_type_ids, M2MProxy)
                self.assertIn(surface_water, offered)
                self.assertIn(self.sample_type, offered)
                line.sample_type_id = surface_water
                line.product_template_id = self.lead_product
                self.assertEqual(line.sample_type_id, surface_water)
                offered = assert_instance(line.offered_sample_type_ids, M2MProxy)
                self.assertIn(self.sample_type, offered)
                self.assertNotIn(cabbage, offered)
            order = form.save()

        self.assertEqual(order.order_line.sample_type_id, surface_water)
