from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .laboratory_files_case import LaboratoryFilesCase
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    OWNER_ROLE,
    PERMISSION_DENIED,
    RAW_DATA,
    RESULT,
    UPLOAD_ONLY,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_LABORATORY_FOLDER,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_WORKFLOW_CONFIRMATION,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestLaboratorySampleFolders(LaboratoryFilesCase, RequestCase):
    """The head of the department that tests the lead sample creates its folders."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.head = cls.create_head("hoa.head", "sample_read_all", "laboratory_folder_create_all")
        cls.department.manager_id = cls.head.employee_id

    @classmethod
    def create_head(cls, login, *permissions, department=None):
        person = cls.env[MODEL_PERSON].create(
            {
                "name": "Le Thi Hoa",
                "login": login,
                "department_id": (department or cls.department).id,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
                            for code in permissions
                        ]
                    )
                ],
            }
        )
        return person.user_id

    def folders_of(self, sample):
        return self.env[MODEL_LABORATORY_FOLDER].search([("sample_id", "=", sample.id)])

    def test_the_head_creates_the_raw_data_and_result_folders_owned_by_them(self):
        sample = self.sample.with_user(self.head).with_context(review_laboratory_folders=True)
        confirmation = sample.action_create_laboratory_folders()
        step = sample.env[MODEL_WORKFLOW_CONFIRMATION].browse(confirmation["res_id"])
        self.assertIn(sample.code, assert_instance(step.summary, str))
        self.assertFalse(self.folders_of(self.sample))

        action = step.action_confirm()

        folders = self.folders_of(self.sample)
        self.assertEqual(sorted(folders.mapped("category")), sorted([RAW_DATA, RESULT]))
        self.assertEqual(folders.owner_id, self.head)
        self.assertEqual(set(folders.mapped("sync_mode")), {UPLOAD_ONLY})
        self.assertFalse(folders.rule_ids)
        self.assertEqual(folders.member_ids.filtered(lambda member: member.role == OWNER_ROLE).user_id, self.head)
        domain = assert_instance(action["domain"], list)
        self.assertEqual(self.env[MODEL_LABORATORY_FOLDER].search(domain), folders)
        self.assertFalse(self.sample.laboratory_folders_missing)

    def test_the_folders_are_named_after_the_lab_code_only(self):
        self.sample.with_user(self.head).action_create_laboratory_folders()

        for folder in self.folders_of(self.sample):
            with self.subTest(category=folder.category):
                self.assertTrue(assert_instance(folder.name, str).startswith(assert_instance(self.sample.code, str)))
                self.assertEqual(folder.root, f"{self.sample.code}-{folder.category}")
                self.assertNotIn(self.sample.customer_sample_name, assert_instance(folder.name, str))

    def test_each_reader_reads_the_folder_category_in_their_language(self):
        self.env["res.lang"]._activate_lang("vi_VN")
        self.env["ir.model.fields.selection"].search(
            [
                ("field_id.model", "=", MODEL_LABORATORY_FOLDER),
                ("field_id.name", "=", "category"),
                ("value", "=", RAW_DATA),
            ]
        ).update_field_translations("name", {"vi_VN": "Dữ liệu thô"})

        self.sample.with_user(self.head).with_context(lang="en_US").action_create_laboratory_folders()

        raw_data = self.folders_of(self.sample).filtered(lambda folder: folder.category == RAW_DATA)
        self.assertEqual(raw_data.with_context(lang="vi_VN").name, f"{self.sample.code} Dữ liệu thô")
        self.assertEqual(raw_data.with_context(lang="en_US").name, f"{self.sample.code} Raw Data")

    def test_creating_the_folders_twice_adds_no_second_folder_of_a_category(self):
        self.sample.with_user(self.head).action_create_laboratory_folders()
        folders = self.folders_of(self.sample)

        self.sample.with_user(self.head).action_create_laboratory_folders()

        self.assertEqual(self.folders_of(self.sample), folders)

    def test_only_the_missing_folder_is_added(self):
        raw_data = self.env[MODEL_LABORATORY_FOLDER].create(
            {"name": "Raw data", "owner_id": self.tester.id, "sample_id": self.sample.id, "category": RAW_DATA}
        )
        self.assertTrue(self.sample.laboratory_folders_missing)

        self.sample.with_user(self.head).action_create_laboratory_folders()

        added = self.folders_of(self.sample) - raw_data
        self.assertEqual(added.category, RESULT)
        self.assertEqual(added.owner_id, self.head)
        self.assertEqual(raw_data.owner_id, self.tester)

    def test_a_person_outside_the_departments_that_test_the_sample_is_refused_its_folders(self):
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        other_head = self.create_head(
            "lan.head", "sample_read_all", "laboratory_folder_create_all", department=microbiology
        )
        microbiology.manager_id = other_head.employee_id

        self.assertRefused(PERMISSION_DENIED, self.sample.with_user(other_head).action_create_laboratory_folders)
        self.assertFalse(self.folders_of(self.sample))

    def test_the_head_needs_the_laboratory_files_permission_and_the_sample(self):
        without_files = self.create_head("minh.head", "sample_read_all")
        self.department.manager_id = without_files.employee_id
        self.assertRefused(PERMISSION_DENIED, self.sample.with_user(without_files).action_create_laboratory_folders)

        without_sample = self.create_head("tuan.head", "laboratory_folder_create_all")
        self.department.manager_id = without_sample.employee_id
        with self.assertRaises(AccessError):
            self.sample.with_user(without_sample).action_create_laboratory_folders()
        self.assertFalse(self.folders_of(self.sample))

    def test_a_folder_of_the_same_name_of_the_head_is_refused(self):
        self.env[MODEL_LABORATORY_FOLDER].create({"name": f"{self.sample.code}-raw", "owner_id": self.head.id})

        with self.assertRaises(UserError):
            self.sample.with_user(self.head).action_create_laboratory_folders()
        self.assertFalse(self.folders_of(self.sample))

    def test_the_sample_form_offers_the_folders_to_people_with_the_laboratory_files_permission(self):
        arch = self.env[MODEL_SAMPLE].with_user(self.head).get_views([(False, "form")])["views"]["form"]["arch"]

        self.assertIn('name="action_create_laboratory_folders"', arch)
        self.assertIn('name="action_open_laboratory_folders"', arch)

    def test_create_laboratory_folders_shows_to_the_head_until_the_sample_is_cancelled(self):
        self.assertTrue(self.sample.with_user(self.head).can_create_laboratory_folders)
        self.assertFalse(self.sample.with_user(self.tester).can_create_laboratory_folders)

        self.sample.sudo().write({"status": "cancelled"})
        self.assertFalse(self.sample.with_user(self.head).can_create_laboratory_folders)
