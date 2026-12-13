from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged

from .request_case import RequestCase
from .signing_ready import sign_shown
from odoo.addons.sol_laboratory.constants.models import MODEL_EXPECTED_SAMPLING, MODEL_PACKAGING_TYPE
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON

SHIPPED = ("bottle", "jar", "bag", "box", "other")


@tagged("post_install", "-at_install")
class TestPackagingTypes(RequestCase):
    """Staff record how many physical samples were handed over or arrived and the packaging they came in, chosen from
    the list the administrator keeps, instead of typing an amount."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.staff = cls.env.ref(ADMINISTRATOR_PERSON)
        cls.bottle = cls.env.ref("sol_laboratory.packaging_type_bottle")
        cls.jar = cls.env.ref("sol_laboratory.packaging_type_jar")

    def test_the_common_types_ship_in_the_list_order(self):
        shipped = [self.env.ref(f"sol_laboratory.packaging_type_{name}") for name in SHIPPED]

        listed = self.env[MODEL_PACKAGING_TYPE].search([("id", "in", [packaging.id for packaging in shipped])])

        self.assertEqual(listed.mapped("name"), ["Bottle", "Jar", "Bag", "Box", "Other"])

    def test_an_archived_type_is_no_longer_offered_and_stays_on_the_records_that_use_it(self):
        self.sample.with_user(self.staff.user_id).action_receive(2, self.jar, "good")

        self.jar.action_archive()

        self.assertNotIn(self.jar, self.env[MODEL_PACKAGING_TYPE].search([]))
        self.assertNotIn(self.jar.id, [found[0] for found in self.env[MODEL_PACKAGING_TYPE].name_search("Jar")])
        self.assertEqual(self.sample.packaging_type_id, self.jar)
        self.assertEqual(self.sample._received_text(), "2 × Jar")

    def test_a_counter_receipt_records_the_samples_received_and_their_packaging(self):
        sample = self.sample.with_user(self.staff.user_id)

        for count, packaging in ((0, self.bottle), (2, False)):
            with self.subTest(count=count, packaging=packaging), self.assertRaises(UserError):
                sample.action_receive(count, packaging, "good")
        sample.action_receive(2, self.bottle, "good")

        self.assertEqual((sample.status, sample.received_count, sample.packaging_type_id), ("received", 2, self.bottle))
        self.assertEqual(sample._received_text(), "2 × Bottle")

    def test_the_receipt_form_asks_for_the_count_and_the_packaging_without_an_amount(self):
        arch = etree.fromstring(self.sample.get_view(view_type="form")["arch"])

        receipt = next(group for group in arch.iter("group") if group.get("string") == "Receipt")
        fields = list(receipt.iter("field"))
        self.assertEqual([field.get("name") for field in fields][:2], ["received_count", "packaging_type_id"])
        packaging = next(field for field in fields if field.get("name") == "packaging_type_id")
        self.assertEqual(packaging.get("required"), "status == 'expected' and not can_start_collection")
        self.assertNotIn("received_quantity", self.env["medilab.sample"]._fields)

    def test_a_handover_line_needs_its_packaging_once_recorded_and_shows_the_expected_sampling(self):
        self.env[MODEL_EXPECTED_SAMPLING].create(
            {"sample_id": self.sample.id, "group_number": 1, "container_type": "PET bottle", "amount": 500}
        )
        record = self.handover_for(self.sample)
        line = record.sample_ids
        form = etree.fromstring(record.get_view(view_type="form")["arch"])

        self.assertEqual(form.xpath(".//field[@name='packaging_type_id']/@required"), ["condition"])
        self.assertFalse(form.xpath(".//field[@name='quantity'] | .//field[@name='excess_material']"))
        self.assertEqual(line.sudo().expected_sampling, "500 (PET bottle)")
        line.packaging_type_id = False
        with self.assertRaisesRegex(UserError, "Choose the packaging"):
            sign_shown(record, b"signature-bytes")

    def test_expected_sampling_reads_in_the_language_of_the_handover_view(self):
        sampling = self.env[MODEL_EXPECTED_SAMPLING].create(
            {"sample_id": self.sample.id, "group_number": 1, "container_type": "PET bottle", "amount": 500.5}
        )
        sampling.with_context(lang="vi_VN").container_type = "Chai PET"
        line = self.handover_for(self.sample).sample_ids

        self.assertEqual(line.with_context(lang="vi_VN").expected_sampling, "500,5 (Chai PET)")
        self.assertEqual(line.with_context(lang="en_US").expected_sampling, "500.5 (PET bottle)")

    def test_extra_samples_handed_over_add_no_test(self):
        self.env[MODEL_EXPECTED_SAMPLING].create({"sample_id": self.sample.id, "group_number": 1})
        tests = self.sample.test_ids
        record = self.handover_for(self.sample)
        record.sample_ids.write({"actual_count": 3, "packaging_type_id": self.jar.id})

        sign_shown(record, b"signature-bytes")

        self.assertEqual(record.sample_ids.extra_count, 2)
        self.assertEqual(self.sample.test_ids, tests)
