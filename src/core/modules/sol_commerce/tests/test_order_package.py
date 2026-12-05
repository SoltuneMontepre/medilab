from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_PRODUCT_TEMPLATE
from odoo.addons.sol_laboratory.constants.models import MODEL_ACCREDITATION_CERTIFICATE, MODEL_SAMPLE_TYPE


@tagged("post_install", "-at_install")
class TestOrderPackage(OrderCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.arsenic = cls.create_parameter("Arsenic (As)", cls.group)
        cls.create_price(cls.arsenic, 60000)
        cls.offer(cls.arsenic, cls.sample_type)
        certificate = cls.env[MODEL_ACCREDITATION_CERTIFICATE].search(
            [("scope_line_ids.parameter_ids", "in", cls.parameter.ids)], limit=1
        )
        certificate.scope_line_ids = [cls.scope_line(cls.method, cls.arsenic, cls.sample_type)]
        certificate._recompute_accreditation(cls.method)

    def cart(self):
        return self.make_order([])

    def package_line(self, order):
        return order._catalog_lines().filtered(lambda line: line.product_id.product_tmpl_id == self.package_product)

    def test_a_package_line_costs_the_sum_of_its_parameters(self):
        order = self.make_order([(self.package_product, 2)])

        self.assertEqual(self.package_line(order).price_unit, 150000 + 80000)
        self.assertEqual(order.catalog_total, 2 * 230000)

    def test_unticking_a_parameter_drops_its_price(self):
        order = self.cart()

        order.add_catalog_product(self.package_product, 1, self.parameter)

        line = self.package_line(order)
        self.assertEqual(line._package_parameter_ids(), self.parameter)
        self.assertEqual(line.price_unit, 150000)

    def test_a_parameter_outside_the_package_is_refused(self):
        order = self.cart()

        with self.assertRaisesRegex(UserError, "Arsenic"):
            order.add_catalog_product(self.package_product, 2, self.parameter | self.other | self.arsenic)
        order.add_catalog_product(self.package_product, 1)
        with self.assertRaisesRegex(UserError, "Arsenic"):
            order.change_catalog_package(self.package_line(order), 1, self.parameter | self.arsenic)

        self.assertEqual(self.package_line(order)._package_parameter_ids(), self.parameter | self.other)

    def test_reordering_makes_a_parameter_outside_the_package_a_line_of_its_own(self):
        original = self.make_order([(self.package_product, 2)], status="submitted")
        line = self.package_line(original)
        line.sample_type_id = self.sample_type
        line._set_package_parameters(self.parameter | self.arsenic)

        draft = original.with_user(self.portal).action_reorder()

        self.assertEqual(self.package_line(draft)._package_parameter_ids(), self.parameter)
        alone = draft._catalog_lines().filtered(
            lambda item: item.product_id.product_tmpl_id.parameter_id == self.arsenic
        )
        self.assertEqual(alone.product_uom_qty, 2)
        self.assertEqual(alone.sample_type_id, self.sample_type)

    def test_a_detached_parameter_never_takes_another_sample_type(self):
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-DETACH"})
        draft = self.cart()
        arsenic = self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.arsenic.id)])

        draft._add_detached_parameter(arsenic, 1, cabbage)

        alone = draft._catalog_lines().filtered(lambda item: item.product_id.product_tmpl_id == arsenic)
        self.assertEqual(arsenic._orderable_sample_types(draft.partner_id), self.sample_type)
        self.assertEqual(len(alone), 1)
        self.assertFalse(alone.sample_type_id)

    def held_outside(self):
        """A cart whose package line, saved before packages held only their own parameters, also holds Arsenic."""
        order = self.cart()
        order.add_catalog_product(self.package_product, 1)
        line = self.package_line(order)
        line.sample_type_id = self.sample_type
        line._set_package_parameters(self.parameter | self.other | self.arsenic)
        return order, line

    def test_saving_a_package_keeps_a_parameter_held_outside_it_as_its_own_line(self):
        order, line = self.held_outside()

        order.change_catalog_package(line, 1, self.parameter | self.other)

        alone = order._catalog_lines().filtered(
            lambda item: item.product_id.product_tmpl_id.parameter_id == self.arsenic
        )
        self.assertEqual(alone.sample_type_id, self.sample_type)
        self.assertEqual(line._package_parameter_ids(), self.parameter | self.other)

    def assert_save_refused(self, order, line):
        with self.assertRaisesRegex(UserError, "Arsenic"):
            order.change_catalog_package(line, 1, self.parameter | self.other)
        self.assertIn(self.arsenic, line._package_parameter_ids())

    def test_saving_is_refused_when_a_parameter_held_outside_the_package_is_no_longer_for_sale(self):
        order, line = self.held_outside()
        self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.arsenic.id)]).sale_ok = False

        self.assert_save_refused(order, line)

    def test_saving_is_refused_when_a_parameter_held_outside_the_package_cannot_be_ordered_on_its_sample_type(self):
        order, line = self.held_outside()
        self.archive_in_use(self.arsenic.method_ids)

        self.assert_save_refused(order, line)

    def test_saving_is_refused_when_a_parameter_held_outside_the_package_was_tested_twice_per_package(self):
        order, line = self.held_outside()
        arsenic = line.linked_line_ids.filtered(
            lambda part: part.product_id.product_tmpl_id.parameter_id == self.arsenic
        )
        arsenic.product_uom_qty = 2 * line.product_uom_qty

        self.assert_save_refused(order, line)

    def test_reordering_names_a_package_parameter_it_cannot_order_again(self):
        original = self.make_order([(self.package_product, 1)], status="submitted")
        line = self.package_line(original)
        line.sample_type_id = self.sample_type
        line._set_package_parameters(self.parameter | self.arsenic)
        self.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", self.arsenic.id)]).sale_ok = False

        draft = original.with_user(self.portal).action_reorder()

        self.assertIn(self.arsenic.name, draft.reorder_note or "")

    def test_a_sample_of_a_package_line_takes_the_regulation_of_the_package(self):
        order = self.make_order([(self.package_product, 1), (self.lead_product, 1)])
        order._catalog_lines().sample_type_id = self.sample_type

        order._assign_samples()

        self.assertEqual(order.sample_ids.regulation_id, self.package.regulation_id)

    def test_a_sample_shared_with_a_package_without_a_regulation_takes_none(self):
        unregulated = self.create_package((self.parameter, 1), code="PKG-NONE", sample_type=self.sample_type)
        # Only a package an upgrade could not give a regulation has none, as the field is required: the column is
        # left nullable, as such an upgrade leaves it, for the length of the test.
        self.env.cr.execute("ALTER TABLE medilab_service_package ALTER COLUMN regulation_id DROP NOT NULL")
        self.env.cr.execute("UPDATE medilab_service_package SET regulation_id = NULL WHERE id = %s", [unregulated.id])
        unregulated.invalidate_recordset(["regulation_id"])
        product = self.env[MODEL_PRODUCT_TEMPLATE].search([("service_package_id", "=", unregulated.id)])
        order = self.make_order([(self.package_product, 1)])
        order.order_line = [Command.create({"product_id": product.product_variant_ids.id, "product_uom_qty": 1})]
        order._catalog_lines().sample_type_id = self.sample_type

        order._assign_samples()

        self.assertFalse(order.sample_ids.regulation_id)

    def test_a_package_keeps_at_least_one_parameter(self):
        order = self.cart()

        with self.assertRaisesRegex(UserError, "at least one parameter"):
            order.add_catalog_product(self.package_product, 1, self.parameter.browse())

    def test_the_same_choice_raises_the_quantity_and_another_choice_adds_a_line(self):
        order = self.cart()

        order.add_catalog_product(self.package_product, 1)
        order.add_catalog_product(self.package_product, 1, self.parameter | self.other)
        order.add_catalog_product(self.package_product, 1, self.other)

        lines = self.package_line(order)
        self.assertEqual(sorted(lines.mapped("product_uom_qty")), [1, 2])
        self.assertEqual(sorted(lines.mapped("price_unit")), [80000, 230000])
