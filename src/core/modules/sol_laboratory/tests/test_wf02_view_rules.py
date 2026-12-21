from lxml import etree

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_UI_VIEW
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestWf02ViewRules(TransactionCase):
    def view_arch(self, xml_id: str) -> etree._Element:
        view = reference_as(self.env[MODEL_IR_UI_VIEW], f"sol_laboratory.{xml_id}")
        return etree.fromstring(assert_instance(view.arch, str).encode())

    def element(self, arch: etree._Element, path: str) -> etree._Element:
        return assert_instance(arch.find(path), etree._Element)

    def test_handover_requires_the_recorded_sample_details_without_allowing_new_requests(self):
        arch = self.view_arch("view_medilab_handover_record_form")
        request = self.element(arch, ".//field[@name='request_id']")
        self.assertIn("no_create", request.get("options", ""))
        self.assertEqual(self.element(arch, ".//field[@name='physical_state']").get("required"), "condition")
        self.assertEqual(self.element(arch, ".//field[@name='actual_count']").get("required"), "condition")
        self.assertIsNone(self.element(arch, ".//field[@name='condition']").get("required"))

    def test_confirmed_request_sample_fields_are_readonly_and_parameters_are_not_repeated(self):
        arch = self.view_arch("view_medilab_test_request_form")
        sample_type = self.element(arch, ".//field[@name='sample_ids']//field[@name='sample_type_id']")
        self.assertEqual(sample_type.get("readonly"), "parent.status != 'draft'")
        self.assertFalse(arch.findall(".//field[@name='sample_ids']//field[@name='test_ids']"))

    def test_starting_collection_requires_confirmation(self):
        arch = self.view_arch("view_medilab_task_form")
        self.element(arch, ".//button[@name='action_open_start_collection'][@string='Start Collection']")
        samples = self.element(arch, ".//page[@name='collection_samples']//field[@name='collection_sample_ids']")
        self.assertEqual(
            [field.get("name") for field in samples.findall("./list/field")],
            [
                "code",
                "sample_type_id",
                "handover_step",
                "status",
                "handover_departments",
                "label_printed_at",
                "label_attached_at",
                "can_take_back_handover",
            ],
        )

    def test_arrival_confirmation_shows_sample_outcomes_and_expected_amounts(self):
        arch = self.view_arch("view_medilab_sample_arrival_form")
        expected = {
            "receiving_line_ids": [
                "sample_id",
                "actual_count",
                "packaging_type_id",
                "physical_state",
                "condition",
            ],
            "uncollected_sample_ids": ["code", "sample_type_id", "expected_amount"],
        }
        for field_name, field_names in expected.items():
            field = self.element(arch, f".//field[@name='{field_name}']")
            self.assertEqual(field.get("readonly"), "1")
            self.assertEqual([item.get("name") for item in field.findall("./list/field")], field_names)

    def test_task_list_gives_the_name_column_room(self):
        arch = self.view_arch("view_medilab_task_list")
        self.assertEqual(self.element(arch, ".//field[@name='name']").get("width"), "[300]")

    def test_request_cancel_confirms_its_cascade(self):
        arch = self.view_arch("view_medilab_test_request_form")
        self.element(arch, ".//button[@name='action_open_request_cancellation']")
        preview = self.view_arch("view_medilab_test_request_cancellation_form")
        sample_list = self.element(preview, ".//field[@name='sample_ids']/list")
        self.assertEqual([node.get("name") for node in sample_list.iter("field")], ["code", "sample_type_id", "status"])

    def test_audit_views_keep_technical_document_ids_internal(self):
        for xml_id in ("view_medilab_audit_entry_list", "view_medilab_audit_entry_form"):
            arch = self.view_arch(xml_id)
            self.assertFalse(arch.findall(".//field[@name='document_model']"))
            self.assertFalse(arch.findall(".//field[@name='document_id']"))

    def test_collect_again_requires_confirmation(self):
        arch = self.view_arch("view_medilab_sample_form")
        button = self.element(arch, ".//button[@name='action_request_recollection']")
        self.assertTrue(button.get("confirm"))
