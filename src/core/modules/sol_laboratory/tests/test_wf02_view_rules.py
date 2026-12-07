from lxml import etree

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestWf02ViewRules(TransactionCase):
    def view_arch(self, xml_id):
        return etree.fromstring(self.env.ref(f"sol_laboratory.{xml_id}").arch_db.encode())

    def test_handover_requires_the_recorded_sample_details_without_allowing_new_requests(self):
        arch = self.view_arch("view_medilab_handover_record_form")
        request = arch.xpath(".//field[@name='request_id']")[0]
        self.assertIn("no_create", request.get("options", ""))
        self.assertEqual(arch.xpath(".//field[@name='physical_state']")[0].get("required"), "sample_id")
        self.assertEqual(arch.xpath(".//field[@name='actual_count']")[0].get("required"), "sample_id")
        self.assertEqual(arch.xpath(".//field[@name='condition']")[0].get("required"), "sample_id")

    def test_confirmed_request_sample_fields_are_readonly_and_parameters_are_not_repeated(self):
        arch = self.view_arch("view_medilab_test_request_form")
        sample_type = arch.xpath(".//field[@name='sample_ids']//field[@name='sample_type_id']")[0]
        self.assertEqual(sample_type.get("readonly"), "parent.status != 'draft'")
        self.assertFalse(arch.xpath(".//field[@name='sample_ids']//field[@name='test_ids']"))

    def test_starting_collection_requires_confirmation(self):
        arch = self.view_arch("view_medilab_task_form")
        button = arch.xpath(".//button[@name='action_start' and @string='Start Collection']")[0]
        self.assertTrue(button.get("confirm"))
        samples = arch.xpath(".//page[@name='collection_samples']//field[@name='collection_sample_ids']")[0]
        self.assertEqual(
            samples.xpath("./list/field/@name"),
            ["code", "sample_type_id", "status"],
        )

    def test_arrival_confirmation_shows_sample_outcomes_and_statuses(self):
        arch = self.view_arch("view_medilab_sample_arrival_form")
        expected = {
            "receiving_sample_ids": [
                "code",
                "status",
                "received_count",
                "packaging_type_id",
                "physical_state",
                "condition",
            ],
            "uncollected_sample_ids": ["code", "sample_type_id", "status"],
        }
        for field_name, field_names in expected.items():
            field = arch.xpath(f".//field[@name='{field_name}']")[0]
            self.assertEqual(field.get("readonly"), "1")
            self.assertEqual(field.xpath("./list/field/@name"), field_names)

    def test_task_list_gives_the_name_column_room(self):
        arch = self.view_arch("view_medilab_task_list")
        self.assertEqual(arch.xpath(".//field[@name='name']/@width")[0], "[300]")

    def test_request_cancel_confirms_its_cascade(self):
        arch = self.view_arch("view_medilab_test_request_form")
        button = arch.xpath(".//button[@name='action_cancel']")[0]
        self.assertIn("All its samples and sample tests will be cancelled.", button.get("confirm", ""))

    def test_audit_views_keep_technical_document_ids_internal(self):
        for xml_id in ("view_medilab_audit_entry_list", "view_medilab_audit_entry_form"):
            arch = self.view_arch(xml_id)
            self.assertFalse(arch.xpath(".//field[@name='document_model']"))
            self.assertFalse(arch.xpath(".//field[@name='document_id']"))

    def test_collect_again_requires_confirmation(self):
        arch = self.view_arch("view_medilab_sample_form")
        button = arch.xpath(".//button[@name='action_request_recollection']")[0]
        self.assertTrue(button.get("confirm"))
