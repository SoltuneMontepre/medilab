from lxml import etree

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import tagged

from .laboratory_editing_case import LaboratoryEditingCase
from .laboratory_sample_folder_case import LaboratorySampleFolderCase
from odoo.addons.sol_laboratory.constants.laboratory_editing import NOT_EDITABLE, REPORT
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    MEMBER_ROLE,
    RAW_DATA,
    RESULT,
)
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_FILE, MODEL_LABORATORY_FOLDER
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError


@tagged("post_install", "-at_install")
class TestLaboratoryEditingOpenFromList(LaboratoryEditingCase, LaboratorySampleFolderCase):
    def editor_action(self, file):
        return {"type": "ir.actions.act_url", "url": f"/medilab/laboratory-files/{file.id}/edit", "target": "new"}

    def file_in(self, category, path="Kết quả.xlsx"):
        """A saved file of a new folder of the category."""
        folder = self.folder_of_category(category, name=f"HPLC {category or 'none'}")
        file = self.file_of(path, folder)
        self.save(file, "Kết quả, bản 1")
        return file

    def form_arch(self, user):
        views = self.env[MODEL_LABORATORY_FILE].with_user(user).get_views([(False, "form")])["views"]
        return etree.fromstring(views["form"]["arch"])

    def test_the_files_list_opens_the_form_of_every_file(self):
        views = self.env[MODEL_LABORATORY_FILE].with_user(self.member).get_views([(False, "list")])["views"]
        arch = etree.fromstring(views["list"]["arch"])

        self.assertIsNone(arch.get("action"))
        self.assertIsNone(arch.get("type"))

    def test_the_folder_files_tab_opens_the_form_of_every_file(self):
        folder_views = self.env[MODEL_LABORATORY_FOLDER].with_user(self.member).get_views([(False, "form")])["views"]
        folder_files = etree.fromstring(folder_views["form"]["arch"]).find(".//field[@name='file_ids']/list")

        if folder_files is None:
            self.fail("The folder form lists no files.")
        self.assertIsNone(folder_files.get("action"))

    def test_the_form_offers_the_editor_only_to_people_who_may_edit_the_file_online(self):
        for user in (self.tester, self.member):
            with self.subTest(user=user.login):
                button = self.form_arch(user).find(".//header/button[@name='action_open_editor']")
                if button is None:
                    self.fail("The file's form has no button to open the editor.")
                self.assertEqual(button.get("type"), "object")
                self.assertEqual(button.get("invisible"), "not can_edit_online")

    def test_a_person_who_writes_an_office_file_opens_its_editor_page_in_a_new_tab(self):
        for user in (self.tester, self.member):
            with self.subTest(user=user.login):
                file = self.file.with_user(user)
                self.assertTrue(file.can_edit_online)
                self.assertEqual(file.action_open_editor(), self.editor_action(self.file))

    def test_opening_the_editor_creates_no_editing_session(self):
        self.file.with_user(self.member).action_open_editor()

        self.assertFalse(self.file.editing_session_ids)

    def test_office_files_of_result_and_working_folders_open_online(self):
        for category in (RESULT, "working", False):
            with self.subTest(category=category):
                file = self.file_in(category).with_user(self.tester)
                self.assertTrue(file.can_edit_online)
                self.assertEqual(file.action_open_editor(), self.editor_action(file))

    def test_raw_data_report_and_non_office_files_are_not_edited_online(self):
        for file in (
            self.file_in(RAW_DATA),
            self.file_in(REPORT),
            self.file_of("2026/run-01.csv"),
            self.file_of("2026/Kết quả.xls"),
        ):
            with self.subTest(path=file.path, folder=file.folder_id.name):
                if not file.current_version_id:
                    self.save(file, file.path)
                self.assertFalse(file.with_user(self.tester).can_edit_online)
                with self.assertRaises(LaboratoryFileError):
                    file.with_user(self.tester).action_open_editor()

    def test_a_file_without_a_version_is_not_edited_online(self):
        file = self.file_of("2026/Mới.xlsx").with_user(self.tester)

        self.assertFalse(file.can_edit_online)
        with self.assertRaises(LaboratoryFileError) as refusal:
            file.action_open_editor()
        self.assertEqual(refusal.exception.code, NOT_EDITABLE)

    def test_a_member_who_may_read_but_not_write_the_file_is_not_offered_the_editor(self):
        for change in ("action_turn_off", "action_archive_folder"):
            with self.subTest(change=change):
                folder = self.folder_of_category(False, name=f"HPLC {change}")
                folder.member_ids = [Command.create({"user_id": self.member.id, "role": MEMBER_ROLE})]
                file = self.file_of("Kết quả.xlsx", folder)
                self.save(file, "Kết quả, bản 1")
                getattr(folder.with_user(self.administrator), change)()

                self.assertFalse(file.with_user(self.member).can_edit_online)
                with self.assertRaises(LaboratoryFileError):
                    file.with_user(self.member).action_open_editor()

    def test_nobody_without_read_access_opens_the_editor(self):
        for user in (self.outsider, self.colleague):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                self.file.with_user(user).action_open_editor()

    def test_an_administrator_who_is_not_a_member_is_not_offered_the_editor(self):
        self.assertFalse(self.file.with_user(self.administrator).can_edit_online)

    def test_opening_the_editor_acts_on_one_file(self):
        other = self.file_of("2026/Kết quả HPLC tháng 11.xlsx")

        with self.assertRaises(ValueError):
            (self.file | other).with_user(self.tester).action_open_editor()
