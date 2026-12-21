import hashlib
from unittest.mock import patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .laboratory_files_case import stored_content
from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    MEMBER_ROLE,
    RAW_DATA,
    RESULT,
    SYNCED,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FOLDER,
    MODEL_MACHINE_BOOKING,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services import laboratory_bucket
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

MEMBER_PERMISSIONS = ("sample.read.all", "laboratory_folder.create.all")


@tagged("post_install", "-at_install")
class TestResultFiles(ResultCase):
    """The result form's file browser lists the sample's folders and files, lets a member upload from the browser, lets
    the Lab Head join missing folders, and links or unlinks file versions only while the result is a draft."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.grant(cls.tester, *MEMBER_PERMISSIONS)
        cls.grant(cls.other_tester, *MEMBER_PERMISSIONS)
        cls.grant(cls.head, *MEMBER_PERMISSIONS)
        cls.sample._create_laboratory_folders(cls.head.user_id)
        cls.folders = cls.env[MODEL_LABORATORY_FOLDER].search([("sample_id", "=", cls.sample.id)])
        cls.raw_data = cls.folders.filtered(lambda folder: folder.category == RAW_DATA)
        cls.result_folder = cls.folders.filtered(lambda folder: folder.category == RESULT)
        cls.raw_data.member_ids = [Command.create({"user_id": cls.tester.user_id.id, "role": MEMBER_ROLE})]
        cls.result_folder.member_ids = [Command.create({"user_id": cls.tester.user_id.id, "role": MEMBER_ROLE})]
        cls.result_folder.archived_at = fields.Datetime.now()

    def save(self, text="mau,Pb\n1,2\n", path="AAS/Pb.csv", folder=None):
        content = stored_content(self.env, text)
        file = self.env[MODEL_LABORATORY_FILE]._get_or_create(folder or self.raw_data, path)
        file._add_version(content=content, source=SYNCED, user=self.tester.user_id)
        return file

    def test_sample_drive_lists_accessible_folders_write_rights_and_files(self):
        file = self.save()
        result = self.enter()
        self.assertIn(self.raw_data, result.upload_folder_ids)
        self.assertNotIn(self.result_folder, result.upload_folder_ids)

        drive = self.env[MODEL_TEST_RESULT].with_user(self.tester.user_id).sample_drive(self.sample.id)
        by_id = {folder["id"]: folder for folder in drive["folders"]}
        self.assertTrue(by_id[self.raw_data.id]["can_write"])
        self.assertFalse(by_id[self.result_folder.id]["can_write"])
        self.assertEqual([entry["id"] for entry in drive["files"]], [file.id])
        self.assertEqual(drive["files"][0]["path"], "AAS/Pb.csv")
        self.assertEqual(drive["files"][0]["version_id"], file.current_version_id.id)

    def test_file_address_returns_presigned_download_url(self):
        file = self.save()
        with patch.object(laboratory_bucket, "read_address", return_value="https://bucket.test/download"):
            url = self.env[MODEL_TEST_RESULT].with_user(self.tester.user_id).file_address(file.id)
        self.assertEqual(url, "https://bucket.test/download")

    def test_sample_drive_names_the_viewer_of_office_and_pdf_files_only(self):
        report = self.save(path="AAS/Pb.docx")
        chart = self.save(text="%PDF", path="AAS/Pb.pdf")
        data = self.save()

        drive = self.env[MODEL_TEST_RESULT].with_user(self.tester.user_id).sample_drive(self.sample.id)

        view_urls = {entry["id"]: entry["view_url"] for entry in drive["files"]}
        self.assertEqual(
            view_urls,
            {
                report.id: f"/medilab/laboratory-files/{report.id}/view",
                chart.id: f"/medilab/laboratory-files/{chart.id}/view",
                data.id: False,
            },
        )

    def test_can_create_sample_folders_and_create_sample_folders(self):
        result = self.enter()
        self.assertFalse(result.can_create_sample_folders)
        other_sample = self.sample.copy({"code": "PTN.RF.01", "status": "received"})
        with patch.object(type(other_sample), "action_create_laboratory_folders") as create_mock:
            self.env[MODEL_TEST_RESULT].with_user(self.head.user_id).create_sample_folders(other_sample.id)
        create_mock.assert_called_once_with()

    def test_lab_head_can_join_sample_folders_and_non_lab_head_cannot(self):
        result = self.enter()
        self.assertFalse(result.can_join_sample_folders)
        with patch.object(type(self.env[MODEL_MACHINE_BOOKING]), "_is_lab_head", return_value=True):
            other_result = self.enter(person=self.other_tester)
            self.assertTrue(other_result.can_join_sample_folders)
            self.env[MODEL_TEST_RESULT].with_user(self.other_tester.user_id).join_sample_folders(self.sample.id)
            other_result.invalidate_recordset(["can_join_sample_folders"])
            self.assertFalse(other_result.can_join_sample_folders)
            self.assertIn(self.other_tester.user_id, self.raw_data.member_ids.user_id)

    def test_only_draft_result_links_files_and_unsaved_result_is_refused(self):
        file = self.save()
        with self.assertRaises(UserError):
            file.with_user(self.tester.user_id).action_link_to_result()

        result = self.enter()
        file.with_user(self.tester.user_id).with_context(test_result_id=result.id).action_link_to_result()
        self.assertIn(file.current_version_id, result.file_version_ids)

        self.send(result)
        with self.assertRaises(UserError):
            result.file_version_ids = [Command.clear()]

    def test_refuses_linking_a_file_from_another_folder(self):
        other_folder = self.env[MODEL_LABORATORY_FOLDER].create({"name": "Other", "owner_id": self.tester.user_id.id})
        other_file = self.save(path="other.csv", folder=other_folder)
        result = self.enter()
        with self.assertRaises(ValidationError):
            result.file_version_ids = [Command.link(assert_instance(other_file.current_version_id.id, int))]

    def test_browser_upload_prepare_parts_status_finalize_and_access_checks(self):
        result = self.enter()
        payload = b"mau,Pb\n1,3.14\n"
        digest = hashlib.sha256(payload).hexdigest()

        with (
            patch.object(laboratory_bucket, "create_upload", return_value="multipart-1"),
            patch.object(laboratory_bucket, "part_address", return_value="https://bucket.test/part-1"),
            patch.object(laboratory_bucket, "uploaded_parts", return_value=[(1, len(payload), '"etag-1"')]),
            patch.object(laboratory_bucket, "complete_upload", return_value=len(payload)),
        ):
            prepared = result.prepare_file_upload(self.raw_data.id, "AAS/browser.csv", len(payload), digest)
            self.assertEqual(prepared["part_count"], 1)
            self.assertIsNone(prepared["failure_code"])

            parts = result.file_upload_parts(prepared["id"], [1])
            self.assertEqual(parts, [{"number": 1, "url": "https://bucket.test/part-1"}])

            status = result.file_upload_status(prepared["id"])
            self.assertEqual(status["id"], prepared["id"])

            finalized = result.finalize_file_upload(prepared["id"])
            self.assertEqual(finalized["id"], prepared["id"])

        with self.assertRaises(LaboratoryFileError):
            result.prepare_file_upload(self.result_folder.id, "AAS/denied.csv", len(payload), digest)

        with self.assertRaises(LaboratoryFileError):
            result.with_user(self.other_tester.user_id).file_upload_status(prepared["id"])
