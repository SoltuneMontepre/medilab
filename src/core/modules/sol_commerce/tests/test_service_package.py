from datetime import timedelta

from odoo.exceptions import ValidationError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tests.form import O2MProxy

from .common import PricingCase
from odoo.addons.sol_commerce.constants.models import MODEL_PRODUCT_TEMPLATE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_REGULATION,
    MODEL_REGULATION_LIMIT,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TYPE,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestServicePackage(PricingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cadmium = cls.create_parameter("Cadmium (Cd)", cls.group)
        cls.cadmium_price = cls.create_price(cls.cadmium, 100000)

    def product_of(self, package):
        return self.env[MODEL_PRODUCT_TEMPLATE].search([("service_package_id", "=", package.id)])

    def test_same_parameter_raises_the_quantity(self):
        package = self.create_package((self.parameter, 1), (self.parameter, 2))

        package.line_ids = [Command.create({"parameter_id": self.parameter.id})]

        self.assertEqual(package.line_ids.mapped("quantity"), [4])

    def test_same_parameter_added_in_the_form_raises_the_quantity(self):
        package = self.create_package((self.parameter, 1))

        with Form(package) as form, assert_instance(form.line_ids, O2MProxy).new() as line:
            line.parameter_id = self.parameter

        self.assertEqual(package.line_ids.mapped("quantity"), [2])

    def test_package_costs_the_sum_of_its_parameters(self):
        package = self.create_package((self.parameter, 2), (self.cadmium, 1))

        self.assertEqual(package.list_price, 2 * 150000 + 100000)
        self.assertEqual(self.product_of(package).list_price, 400000)

    def test_package_price_follows_a_parameter_price_change(self):
        package = self.create_package((self.parameter, 2), (self.cadmium, 1))

        self.cadmium_price.list_price = 120000

        self.assertEqual(package.list_price, 420000)
        self.assertEqual(self.product_of(package).list_price, 420000)

    def test_package_price_follows_its_parameters_changing(self):
        package = self.create_package((self.parameter, 1))
        self.regulate(self.cadmium, self.regulated_type, package.regulation_id)

        package.line_ids = [Command.create({"parameter_id": self.cadmium.id})]

        self.assertEqual(self.product_of(package).list_price, 250000)

    def test_package_with_an_unpriced_parameter_is_not_sold(self):
        unpriced = self.create_parameter("Arsenic (As)", self.group)

        package = self.create_package((self.parameter, 1), (unpriced, 1))

        self.assertFalse(self.product_of(package).sale_ok)

    def test_a_package_follows_a_regulation_that_limits_every_parameter(self):
        package = self.create_package((self.parameter, 1))

        with self.assertRaisesRegex(ValidationError, "Cadmium"):
            package.line_ids = [Command.create({"parameter_id": self.cadmium.id})]

    def test_a_package_is_ordered_on_the_sample_types_its_regulation_limits_every_parameter_on(self):
        cabbage = self.env[MODEL_SAMPLE_TYPE].create({"name": "Cabbage", "code": "LM-CABBAGE"})
        package = self.create_package((self.parameter, 1), (self.cadmium, 1))
        regulation = package.regulation_id
        regulation.sample_type_ids |= cabbage
        self.regulate(self.parameter, cabbage, regulation)

        self.assertEqual(package.sample_type_ids, self.regulated_type)
        self.assertEqual(self.product_of(package)._orderable_sample_types(), self.regulated_type)

        self.regulate(self.cadmium, cabbage, regulation)

        self.assertEqual(package.sample_type_ids, self.regulated_type | cabbage)

    def test_a_package_needs_a_way_of_testing_on_a_sample_type_of_its_regulation(self):
        unoffered = self.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water", "code": "LM-SURFACE"})
        regulation = self.env[MODEL_REGULATION].create(
            {"code": "QCVN TEST-SURFACE", "name": "Surface water", "sample_type_ids": unoffered.ids}
        )
        self.env[MODEL_REGULATION_LIMIT].create(
            {
                "regulation_id": regulation.id,
                "parameter_id": self.parameter.id,
                "sample_type_id": unoffered.id,
                "limit_text": "Not detected",
            }
        )

        with self.assertRaisesRegex(ValidationError, "no way of testing"):
            self.create_package((self.parameter, 1), regulation=regulation)

    def test_a_package_whose_regulation_is_no_longer_in_force_is_not_sold(self):
        package = self.create_package((self.parameter, 1))
        product = self.product_of(package)
        self.assertTrue(product.sale_ok)
        self.assertFalse(package.regulation_notice)

        package.regulation_id.valid_until = self.env[MODEL_SAMPLE]._company_today() - timedelta(days=1)
        package._sync_catalog_product()

        self.assertFalse(product.sale_ok)
        self.assertFalse(product._orderable_sample_types())
        self.assertIn("no longer in force", package.regulation_notice or "")
