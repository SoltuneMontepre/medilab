from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_laboratory.constants.catalog import WAY_BY_METHOD
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACTOR,
    MODEL_TESTING_METHOD,
)


@tagged("post_install", "-at_install")
class TestOrderWays(OrderCase):
    """Lead is tested by AAS by default or by ICP-MS on bottled water; the package holds Lead and Cadmium."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        icp = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 10643:2014", "name": "Lead by ICP-MS", "field_id": cls.testing_field.id}
        )
        cls.icp = cls.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": cls.parameter.id, "method_id": icp.id, "department_id": cls.department.id}
        )
        cls.icp_on_water = cls.offer(cls.parameter, cls.sample_type, cls.icp)

    def lines(self, order):
        lead = order._catalog_lines().filtered(lambda line: line.product_id.product_tmpl_id == self.lead_product)
        package = order._catalog_lines() - lead
        part = package.linked_line_ids.filtered(lambda line: line._own_parameter() == self.parameter)
        return lead, part

    def test_each_parameter_takes_the_default_way_of_its_sample_type(self):
        order = self.make_quotable_order([(self.lead_product, 1), (self.package_product, 1)])

        lead, part = self.lines(order)

        self.assertEqual(lead.sample_type_id, self.sample_type)
        self.assertEqual(lead.parameter_method_id, self.pair)
        self.assertEqual(part.sample_type_id, self.sample_type)
        self.assertEqual(part.parameter_method_id, self.pair)
        self.assertFalse(order._catalog_lines().filtered("linked_line_ids").parameter_method_id)

    def test_a_line_and_a_package_keep_independent_choices(self):
        order = self.make_quotable_order([(self.lead_product, 1), (self.package_product, 1)])
        lead, part = self.lines(order)

        lead.parameter_method_id = self.icp

        self.assertEqual(lead.parameter_method_id, self.icp)
        self.assertEqual(part.parameter_method_id, self.pair)

        order.with_user(self.sales).action_send_quotation()
        values = order.sample_ids._test_request_values()["lines"]
        parameters = [part for line in values for part in line.get("parameters", [line])]
        lead_ways = [item["parameter_method_id"] for item in parameters if item["parameter_id"] == self.parameter.id]
        self.assertEqual(sorted(lead_ways), sorted([self.icp.id, self.pair.id]))

    def test_a_way_that_does_not_test_the_line_is_refused(self):
        order = self.make_quotable_order()

        with self.assertRaisesRegex(ValidationError, "does not test"):
            order._catalog_lines().parameter_method_id = self.other.method_ids[:1]

    def test_an_unavailable_default_is_never_replaced_silently(self):
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-WAYS"})
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create(
            {"name": "Northern Testing Laboratory", "accreditation_expiry": fields.Date.today() + timedelta(days=30)}
        )
        outside = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": self.method.id, "subcontractor_id": subcontractor.id}
        )
        self.offer(self.parameter, cabbage, outside)
        self.offer(self.parameter, cabbage, self.pair)
        self.archive_in_use(subcontractor)
        order = self.make_order(
            [(self.lead_product, 1)],
            status="claimed",
            user_id=self.sales.id,
            advance_method="cash",
            advance_mode="full",
        )
        sample = self.make_sample(order, "Cai bap Da Lat")
        sample.sample_type_id = cabbage
        line = order._catalog_lines()
        line.sample_id = sample

        self.assertFalse(line.parameter_method_id)
        self.assertEqual(line.offered_method_ids, self.pair)
        self.assertIn("cannot be tested now", line.default_way_notice or "")
        self.assertNotIn(subcontractor.name, line.default_way_notice or "")
        self.set_drop_off(order)
        with self.assertRaisesRegex(UserError, "Choose a way of testing"):
            order.with_user(self.sales).action_send_quotation()

        line.parameter_method_id = self.pair
        order.with_user(self.sales).action_send_quotation()
        self.assertTrue(order.quotation_ids)

    def test_a_method_tested_in_house_and_by_a_subcontractor_is_offered_once(self):
        northern = self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"})
        aas_northern, icp_northern = self.env[MODEL_PARAMETER_METHOD].create(
            [
                {"parameter_id": self.parameter.id, "method_id": method.id, "subcontractor_id": northern.id}
                for method in (self.method, self.icp.method_id)
            ]
        )
        for way in (aas_northern, icp_northern):
            self.offer(self.parameter, self.sample_type, way)
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-SHARED"})
        self.offer(self.parameter, cabbage, icp_northern)
        self.offer(self.parameter, cabbage, self.icp)
        order = self.make_quotable_order([(self.lead_product, 1), (self.package_product, 1)])
        lead, part = self.lines(order)

        self.assertEqual(lead.offered_method_ids, self.pair | self.icp)
        self.assertEqual(part.offered_method_ids, self.pair | self.icp)
        self.assertEqual(self.parameter._offered_ways(cabbage), icp_northern)
        self.assertEqual(
            icp_northern.with_context(**{WAY_BY_METHOD: True}).display_name,
            self.icp.with_context(**{WAY_BY_METHOD: True}).display_name,
        )
        self.assertIn(northern.name, icp_northern.display_name or "")

    def test_the_quotation_names_each_way_by_its_method_and_never_its_subcontractor(self):
        northern = self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"})
        oes = self.env[MODEL_TESTING_METHOD].create(
            {"code": "SMEWW 3125B:2017", "name": "Lead by ICP-OES", "field_id": self.testing_field.id}
        )
        outsourced = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": oes.id, "subcontractor_id": northern.id}
        )
        self.offer(self.parameter, self.sample_type, outsourced)
        order = self.make_quotable_order([(self.lead_product, 1), (self.package_product, 1)])
        lead, part = self.lines(order)
        lead.parameter_method_id = outsourced

        html = self.env["ir.actions.report"]._render_qweb_html("sale.action_report_saleorder", order.ids)[0].decode()

        self.assertIn(oes.display_name, html)
        self.assertIn(part.parameter_method_id.method_id.display_name, html)
        self.assertNotIn(northern.name, html)

    def test_a_way_the_customer_tests_as_a_subcontractor_is_never_offered_to_it(self):
        own = self.env[MODEL_SUBCONTRACTOR].create({"partner_id": self.customer.id})
        method = self.env[MODEL_TESTING_METHOD].create(
            {"code": "SMEWW 3125B:2017", "name": "Lead by ICP-OES", "field_id": self.testing_field.id}
        )
        own_way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": method.id, "subcontractor_id": own.id}
        )
        self.offer(self.parameter, self.sample_type, own_way)
        order = self.make_quotable_order()
        line = order._catalog_lines()

        self.assertIn(own_way, self.parameter._offered_ways(self.sample_type))
        self.assertEqual(line.offered_method_ids, self.pair | self.icp)

    def test_an_accepted_way_changes_only_through_a_revision(self):
        order = self.sent_order()

        with self.assertRaisesRegex(UserError, "revise it"):
            order._catalog_lines().with_user(self.sales).parameter_method_id = self.icp

        order.with_user(self.sales).action_revise_quotation()
        order._catalog_lines().with_user(self.sales).parameter_method_id = self.icp
        self.assertEqual(order._catalog_lines().parameter_method_id, self.icp)

    def test_catalog_changes_after_acceptance_change_neither_the_order_nor_its_tests(self):
        order = self.make_confirmed_order([(self.lead_product, 1), (self.package_product, 1)])
        lead, part = self.lines(order)

        self.icp_on_water.is_default = True
        self.package.line_ids.filtered(lambda line: line.parameter_id == self.other).unlink()

        self.assertEqual(lead.parameter_method_id, self.pair)
        self.assertEqual(part.parameter_method_id, self.pair)
        self.assertEqual(len(part.linked_line_id.linked_line_ids), 2)
        tests = order.sudo().test_request_id.sample_ids.test_ids
        self.assertEqual(len(tests), 3)
        self.assertEqual(tests.filtered(lambda test: test.parameter_id == self.parameter).accepted_method_id, self.pair)
        self.assertEqual(
            tests.filtered(lambda test: test.parameter_id == self.parameter).parameter_method_id, self.pair
        )

    def test_a_sample_test_keeps_to_its_accepted_way(self):
        order = self.make_confirmed_order()
        test = order.sudo().test_request_id.sample_ids.test_ids

        with self.assertRaisesRegex(ValidationError, "another method needs a revised quotation"):
            test.parameter_method_id = self.icp
        with self.assertRaisesRegex(UserError, "only through a revised quotation"):
            test.accepted_method_id = self.icp

    def test_a_revised_quotation_keeps_the_package_price_and_contents(self):
        order = self.make_quotable_order([(self.package_product, 1)])
        order.with_user(self.sales).action_send_quotation()
        package_line = order._catalog_lines()
        price = package_line.price_unit

        self.lead_price.list_price = 170000
        self.package.line_ids.filtered(lambda line: line.parameter_id == self.other).unlink()
        order.with_user(self.sales).action_revise_quotation()

        self.assertEqual(package_line.price_unit, price)
        self.assertEqual(
            package_line.linked_line_ids.product_id.product_tmpl_id.parameter_id, self.parameter | self.other
        )
        self.assertEqual(package_line.linked_line_ids.parameter_method_id.parameter_id, self.parameter | self.other)

    def test_only_sample_types_offered_for_a_package_can_be_chosen(self):
        order = self.make_order([(self.package_product, 1)])
        line = order._catalog_lines()
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-CART"})

        self.assertEqual(line._sample_type_choices(), self.sample_type)
        self.assertNotIn(cabbage, line._sample_type_choices())
