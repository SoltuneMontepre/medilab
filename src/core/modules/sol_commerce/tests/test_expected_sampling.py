from odoo.exceptions import UserError
from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_commerce.constants.models import MODEL_PRODUCT_TEMPLATE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_METHOD,
    MODEL_RES_LANG,
    MODEL_TEST_REQUEST,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id


@tagged("post_install", "-at_install")
class TestExpectedSampling(OrderCase):
    """Lead needs 500 mL in an acidified polyethylene bottle; Cadmium is tested by its own method, which needs 250 mL in
    a chilled glass bottle. The package holds Lead and Cadmium."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ml = cls.env[MODEL_MEASUREMENT_UNIT].create({"name": "mL (sampling)", "category_id": cls.category.id})
        cls.cadmium_method = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "TEST-CADMIUM-AAS", "name": "Cadmium by AAS", "field_id": cls.testing_field.id}
        )
        cls.cadmium_way = cls.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": cls.other.id, "method_id": cls.cadmium_method.id, "department_id": cls.department.id}
        )
        cls.offer(cls.other, cls.sample_type, cls.cadmium_way, is_default=True)
        cls.cadmium_product = cls.env[MODEL_PRODUCT_TEMPLATE].search([("parameter_id", "=", cls.other.id)], limit=1)
        cls.lead_requirement = cls.require(cls.method, 500, "Polyethylene bottle", "Acidified with HNO3")
        cls.cadmium_requirement = cls.require(cls.cadmium_method, 250, "Sterile glass bottle", "Chilled at 2-8 °C")

    @classmethod
    def require(cls, method, amount, container, preservation, unit=None):
        return cls.require_sampling(
            method,
            cls.sample_type,
            amount=amount,
            unit_id=(unit or cls.ml).id,
            container_type=container,
            preservation=preservation,
        )

    def entry(self, order):
        entries = self.entries(order)
        self.assertEqual(len(entries), 1)
        return entries[0]

    def entries(self, order):
        return order._expected_sampling()

    def test_each_ordered_object_is_its_own_sample_with_the_sampling_of_its_own_tests(self):
        order = self.make_quotable_order([(self.lead_product, 2), (self.cadmium_product, 3)])

        entries = self.entries(order)

        self.assertEqual([entry["expected"] for entry in entries], [2, 2, 1])
        self.assertEqual(
            [(group["container_type"], group["amounts"][0][0]) for group in entries[0]["groups"]],
            [("Polyethylene bottle", 500), ("Sterile glass bottle", 250)],
        )
        self.assertEqual(
            [(group["container_type"], group["amounts"][0][0]) for group in entries[2]["groups"]],
            [("Sterile glass bottle", 250)],
        )
        self.assertNotIn("objects", entries[0])
        self.assertIn("o_medilab_expected", order.expected_sampling_html or "")

    def test_cart_lines_not_on_a_sample_are_counted_by_sample_type(self):
        order = self.make_order([(self.lead_product, 2), (self.cadmium_product, 3)])
        order.order_line.sample_type_id = self.sample_type

        entries = self.entries(order)

        self.assertEqual([entry["name"] for entry in entries], [self.sample_type.name] * 3)
        self.assertEqual([entry["expected"] for entry in entries], [2, 2, 1])

    def test_package_parameters_use_their_retained_ways(self):
        order = self.make_quotable_order([(self.package_product, 3)])
        self.assertEqual([entry["expected"] for entry in self.entries(order)], [2, 2, 2])

        cadmium = order._catalog_lines().linked_line_ids.filtered(lambda line: line._own_parameter() == self.other)
        cadmium.parameter_method_id = self.other.method_ids - self.cadmium_way

        entries = self.entries(order)
        self.assertEqual([entry["expected"] for entry in entries], [1, 1, 1])
        self.assertEqual(entries[0]["groups"][0]["amounts"], [(500, self.ml)])

    def test_same_container_and_preservation_add_their_amounts(self):
        self.cadmium_requirement.write(
            {"container_type": "polyethylene  BOTTLE", "preservation": "acidified with HNO3"}
        )
        order = self.make_quotable_order([(self.lead_product, 2), (self.cadmium_product, 3)])

        entries = self.entries(order)

        self.assertEqual([entry["expected"] for entry in entries], [1, 1, 1])
        self.assertEqual(entries[0]["groups"][0]["amounts"], [(750, self.ml)])
        self.assertEqual(entries[2]["groups"][0]["amounts"], [(250, self.ml)])

    def test_different_container_or_preservation_form_separate_groups(self):
        order = self.make_quotable_order([(self.lead_product, 1), (self.cadmium_product, 1)])
        for values in ({"container_type": "Polyethylene bottle"}, {"preservation": "Acidified with HNO3"}):
            self.cadmium_requirement.write(
                {"container_type": "Sterile glass bottle", "preservation": "Chilled at 2-8 °C", **values}
            )

            self.assertEqual(len(self.entry(order)["groups"]), 2)

    def test_amounts_in_other_units_are_listed_apart_in_their_group(self):
        grams = self.env[MODEL_MEASUREMENT_UNIT].create({"name": "g (sampling)", "category_id": self.category.id})
        self.cadmium_requirement.write(
            {"container_type": "Polyethylene bottle", "preservation": "Acidified with HNO3", "unit_id": grams.id}
        )
        order = self.make_quotable_order([(self.lead_product, 2), (self.cadmium_product, 1)])

        entries = self.entries(order)

        self.assertEqual([entry["expected"] for entry in entries], [1, 1])
        self.assertEqual(entries[0]["groups"][0]["amounts"], [(500, self.ml), (250, grams)])
        self.assertEqual(entries[1]["groups"][0]["amounts"], [(500, self.ml)])

    def test_a_method_whose_requirement_was_removed_is_listed_and_stops_the_quotation(self):
        order = self.make_quotable_order([(self.lead_product, 2), (self.cadmium_product, 3)])
        self.cadmium_requirement.unlink()

        entries = self.entries(order)

        self.assertEqual([entry["missing"] for entry in entries], [self.cadmium_method] * 3)
        self.assertEqual([entry["expected"] for entry in entries], [1, 1, 0])
        with self.assertRaisesRegex(UserError, "can no longer be offered"):
            order.with_user(self.sales).action_send_quotation()

    def test_accepted_quotation_keeps_its_sampling_when_the_catalog_changes(self):
        self.env[MODEL_RES_LANG]._activate_lang("vi_VN")
        self.lead_requirement.update_field_translations("container_type", {"vi_VN": "Chai PE"})
        order = self.make_quotable_order([(self.lead_product, 2), (self.cadmium_product, 3)])
        order.with_user(self.sales).action_send_quotation()
        self.pay_advance(order)
        quotation = order._latest_quotation()
        self.assertEqual(quotation.status, "accepted")

        self.lead_requirement.write({"amount": 1000, "container_type": "Glass jar"})

        rows = [("Polyethylene bottle", 500)] * 2 + [("Sterile glass bottle", 250)] * 3
        self.assertEqual(
            sorted(quotation.sampling_ids.mapped(lambda row: (row.container_type, row.amount))), sorted(rows)
        )
        self.assertEqual(self.entries(order)[0]["groups"][0]["container_type"], "Polyethylene bottle")
        order.with_user(self.sales).action_confirm_order()
        samples = self.env[MODEL_TEST_REQUEST].browse(persisted_id(order.test_request_id)).sample_ids
        self.assertEqual(sorted(samples.mapped("expected_sample_count")), [1, 2, 2])
        self.assertEqual(
            sorted(samples.expected_sampling_ids.mapped(lambda row: (row.container_type, row.amount))), sorted(rows)
        )
        kept = samples.expected_sampling_ids.filtered(lambda row: row.amount == 500)
        self.assertEqual(set(kept.with_context(lang="vi_VN").mapped("container_type")), {"Chai PE"})

    def test_a_revision_recalculates_from_the_catalog(self):
        order = self.make_quotable_order([(self.lead_product, 1)])
        order.with_user(self.sales).action_send_quotation()
        self.lead_requirement.amount = 1000
        self.assertEqual(self.entry(order)["groups"][0]["amounts"], [(500, self.ml)])

        order.with_user(self.sales).action_revise_quotation()

        self.assertEqual(self.entry(order)["groups"][0]["amounts"], [(1000, self.ml)])
