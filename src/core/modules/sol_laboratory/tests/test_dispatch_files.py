import re
from secrets import token_urlsafe
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from .dispatch_case import DispatchCase
from .laboratory_files_case import stored_content
from odoo.addons.sol_laboratory.constants.laboratory_files import RESULT, SYNCED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FOLDER,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.services import laboratory_bucket

DOWNLOAD_ADDRESS = "https://bucket.test/download"


@tagged("post_install", "-at_install")
class TestDispatchFiles(HttpCase, DispatchCase):
    """Northern's people upload files for the sample of a received dispatch into its result folder, which the head of
    the testing department owns, and see only the files their people uploaded."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.grant(cls.head, "sample.read.all", "laboratory_folder.create.all")

    def setUp(self):
        super().setUp()
        # The bytes are settled from their size and SHA-256, never written to the bucket.
        content = type(self.env[MODEL_LABORATORY_CONTENT])
        storing = patch.object(content, "_store_bytes", lambda model, data: stored_content(model.env, data.decode()))
        storing.start()
        self.addCleanup(storing.stop)

    def portal(self, dispatch, user=None):
        user = user or self.northern_user
        return self.env[MODEL_SUBCONTRACT_DISPATCH].with_user(user)._portal_dispatches(user, dispatch.id)

    def result_folder(self):
        return self.env[MODEL_LABORATORY_FOLDER].search([("sample_id", "=", self.sample.id), ("category", "=", RESULT)])

    def sign_in(self, user):
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

    def test_a_file_uploaded_from_the_page_reaches_the_samples_result_folder_as_the_person(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in(self.northern_user)
        page = self.url_open(f"/my/dispatches/{dispatch.id}").text
        token = re.search(r'name="csrf_token" value="([^"]+)"', page)
        self.assertTrue(token)

        answer = self.url_open(
            f"/my/dispatches/{dispatch.id}/files",
            data={"csrf_token": token and token.group(1), "sample_id": str(self.sample.id)},
            files={"files": ("Pb report.pdf", b"lead 7 mg/kg")},
        )

        folder = self.result_folder()
        file = folder.file_ids
        self.assertEqual(folder.owner_id, self.head.user_id)
        self.assertEqual(file.path, f"{self.northern.code}/Pb report.pdf")
        self.assertEqual(file.current_version_id.user_id, self.northern_user)
        self.assertEqual(file.current_version_id.size, len(b"lead 7 mg/kg"))
        self.assertIn("Pb report.pdf", answer.text)
        self.assertNotIn(self.customer.name, answer.text)

    def test_the_page_lists_only_the_files_the_subcontractors_people_uploaded(self):
        dispatch = self.receive_dispatch(self.outsource())
        ours = self.portal(dispatch)._portal_upload(self.sample.id, "Pb report.pdf", b"lead 7 mg/kg")
        laboratory = self.env[MODEL_LABORATORY_FILE]._get_or_create(self.result_folder(), "Internal/Pb.xlsx")
        laboratory._add_version(content=stored_content(self.env, "internal"), source=SYNCED, user=self.head.user_id)

        files = self.portal(dispatch)._portal_files()

        self.assertEqual(files, {self.sample: [ours]})
        with self.assertRaises(UserError):
            self.portal(dispatch)._portal_file_address(laboratory.current_version_id.id)

    def test_a_listed_file_downloads_from_the_bucket_and_the_download_is_audited_as_the_person(self):
        dispatch = self.receive_dispatch(self.outsource())
        version = self.portal(dispatch)._portal_upload(self.sample.id, "Pb report.pdf", b"lead 7 mg/kg")

        with patch.object(laboratory_bucket, "read_address", return_value=DOWNLOAD_ADDRESS):
            address = self.portal(dispatch)._portal_file_address(version.id)

        entry = self.env[MODEL_AUDIT_ENTRY].search(
            [
                ("document_model", "=", MODEL_LABORATORY_FILE),
                ("document_id", "=", version.file_id.id),
                ("action", "=", "download"),
            ]
        )
        self.assertEqual(address, DOWNLOAD_ADDRESS)
        self.assertEqual(entry.user_id, self.northern_user)

    def test_a_file_is_uploaded_only_once_the_dispatch_is_received(self):
        dispatch = self.send_dispatch(self.outsource())

        with self.assertRaises(UserError):
            self.portal(dispatch)._portal_upload(self.sample.id, "Pb report.pdf", b"lead 7 mg/kg")
        self.assertFalse(self.result_folder())

    def test_another_subcontractors_person_cannot_upload_to_the_dispatch(self):
        dispatch = self.receive_dispatch(self.outsource())

        self.assertFalse(self.portal(dispatch, self.southern_user))

    def test_without_a_head_who_can_own_the_folder_the_person_is_told_to_ask_the_laboratory(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.department.write({"manager_id": False})

        with self.assertRaises(UserError) as refusal:
            self.portal(dispatch)._portal_upload(self.sample.id, "Pb report.pdf", b"lead 7 mg/kg")
        self.assertIn(self.sample.code, str(refusal.exception))
