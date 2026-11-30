from odoo.tests import tagged

from .order_case import OrderCase
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_LANG

ENGLISH = "en_US"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestReaderLanguage(OrderCase):
    """Sales and the customer read an order's texts in their own language, whoever wrote them (SH-08)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env[MODEL_RES_LANG]._activate_lang(VIETNAMESE)
        cls.sample_type.update_field_translations("name", {VIETNAMESE: "Nước đóng chai"})

    def test_a_sample_named_after_its_type_reads_in_each_language(self):
        self.contact.lang = ENGLISH
        order = self.make_order([(self.lead_product, 1)], status="claimed", user_id=self.sales.id)
        order.order_line.sample_type_id = self.sample_type

        order.with_context(lang=ENGLISH)._assign_samples()

        sample = order.sample_ids
        self.assertEqual(sample.with_context(lang=ENGLISH).customer_sample_name, "Bottled water")
        self.assertEqual(sample.with_context(lang=VIETNAMESE).customer_sample_name, "Nước đóng chai")
        self.assertEqual(
            sample._test_request_values()["customer_sample_name"],
            {ENGLISH: "Bottled water", VIETNAMESE: "Nước đóng chai"},
        )

    def test_a_sample_name_a_person_types_reads_the_same_in_every_language(self):
        order = self.make_order([(self.lead_product, 1)], status="claimed", user_id=self.sales.id)
        sample = self.make_sample(order, name="Bottled water")

        sample.with_context(lang=VIETNAMESE).customer_sample_name = "Lavie 1 L"

        self.assertEqual(sample.with_context(lang=ENGLISH).customer_sample_name, "Lavie 1 L")

    def test_a_package_parameter_is_not_described_as_an_option(self):
        self.contact.lang = ENGLISH
        order = self.make_order([(self.package_product, 1)])

        parts = order.order_line.filtered("linked_line_id")
        self.assertTrue(parts)
        self.assertFalse(any(parts.mapped("name")), parts.mapped("name"))

    def test_the_promised_delivery_column_reads_in_vietnamese(self):
        self.env["ir.module.module"]._load_module_terms(["sol_commerce"], [VIETNAMESE], overwrite=True)

        described = self.env["sale.order"].with_context(lang=VIETNAMESE).fields_get(["commitment_date"])
        self.assertEqual(described["commitment_date"]["string"], "Ngày giao hàng cam kết")
