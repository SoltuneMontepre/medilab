import posixpath
from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.laboratory_files import RESULT, UPLOADED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_LABORATORY_FOLDER,
    MODEL_LABORATORY_FOLDER_MEMBER,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_RES_USERS,
    MODEL_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.services.laboratory_paths import normal_text

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchFilesBase
else:
    SubcontractDispatchFilesBase = object


# Phiếu Gửi Thầu Phụ: the files the subcontractor's people upload from the portal to the result folders of the
# dispatch's samples, under a folder named after the subcontractor's code.
class SubcontractDispatchFiles(models.Model, SubcontractDispatchFilesBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    def _portal_samples(self):
        """The samples of the dispatch's tests that are not cancelled, by lab code."""
        self.ensure_one()
        return self.sample_test_ids.filtered(lambda test: test.status != "cancelled").sample_id.sorted("code")

    def _portal_people(self):
        """The portal users of the dispatch's subcontractor, those archived too, so their files stay listed."""
        self.ensure_one()
        return (
            self.env[MODEL_RES_USERS]
            .sudo()
            .with_context(active_test=False)
            .search(
                Domain("share", "=", True)
                & Domain("partner_id.commercial_partner_id", "=", self.subcontractor_id.partner_id.id)
            )
        )

    def _portal_files(self):
        """For each sample of the dispatch, the newest version of each file of its result folder that the
        subcontractor's people uploaded, by path; the laboratory's own files are left out."""
        self.ensure_one()
        samples = self._portal_samples()
        files = {sample: [] for sample in samples}
        versions = (
            self.env[MODEL_LABORATORY_FILE_VERSION]
            .sudo()
            .search(
                Domain("file_id.folder_id.sample_id", "in", samples.ids)
                & Domain("file_id.folder_id.category", "=", RESULT)
                & Domain("user_id", "in", self._portal_people().ids),
                order="id desc",
            )
        )
        newest = {}
        for version in versions:
            newest.setdefault(version.file_id, version)
        for file, version in sorted(newest.items(), key=lambda item: item[0].path_key):
            files[file.folder_id.sample_id].append(version)
        return files

    def _portal_upload(self, sample_id, name, data):
        """A subcontractor's person uploads a file for a sample of the received dispatch into the sample's result
        folder, as a new version of the file of that name; the version records the person."""
        self.ensure_one()
        if self.status != "received":
            raise UserError(self.env._("Confirm receipt of %s before uploading its files.", self.code))
        sample = self._portal_samples().filtered(lambda row: row.id == sample_id)
        if not sample:
            raise UserError(self.env._("Files are uploaded only for a sample of this dispatch."))
        name = normal_text(posixpath.basename((name or "").replace("\\", "/"))).strip()
        if not name or name in (".", ".."):
            raise UserError(self.env._("Choose a file to upload."))
        folder = self._portal_result_folder(sample)
        file = self.env[MODEL_LABORATORY_FILE].sudo()._get_or_create(folder, f"{self._portal_file_directory()}/{name}")
        file._check_can_add_version(self.env.user, None)
        content = self.env[MODEL_LABORATORY_CONTENT].sudo()._store_bytes(data)
        return file._add_version(
            source=UPLOADED, user=self.env.user, content=content, base_version=file.current_version_id
        )

    def _portal_file_directory(self):
        """The folder of the subcontractor's files in a result folder: its code, which names no customer."""
        return (self.subcontractor_id.code or "").replace("/", "-").strip()

    def _portal_result_folder(self, sample):
        """The sample's result folder, created when it has none yet, owned by the head of the department that outsourced
        a test of the sample in the dispatch, or that would have tested it, as assigning a testing task would."""
        folder = (
            self.env[MODEL_LABORATORY_FOLDER]
            .sudo()
            .search([("sample_id", "=", sample.id), ("category", "=", RESULT)], limit=1)
        )
        if folder:
            return folder
        tests = self.sample_test_ids.filtered(lambda test: test.sample_id == sample)
        departments = sample._department_by_test()
        nobody = self.env[MODEL_DEPARTMENT]
        heads = self.env[MODEL_RES_USERS].union(
            *((test._tested_by() or departments.get(test, nobody)).manager_id.user_id for test in tests)
        )
        owner = (
            self.env[MODEL_RES_USERS]
            .sudo()
            .search(
                Domain("id", "in", heads.ids) & self.env[MODEL_LABORATORY_FOLDER_MEMBER]._eligible_domain(), limit=1
            )
        )
        if not owner:
            raise UserError(
                self.env._("The laboratory has no folder for the files of %s yet. Ask it to create one.", sample.code)
            )
        return sample._create_laboratory_folders(owner).filtered(lambda row: row.category == RESULT)

    def _portal_file_address(self, version_id):
        """The presigned address that downloads a version listed on the dispatch's page, recorded in the audit trail as
        a download by the person."""
        self.ensure_one()
        version = next(
            (row for versions in self._portal_files().values() for row in versions if row.id == version_id), None
        )
        if not version:
            raise UserError(self.env._("This file does not exist or you do not have access to it."))
        minutes = self.env[MODEL_RES_CONFIG_SETTINGS].sudo()._get_parameter("laboratory_file_url_minutes")
        address = version._read_address(minutes * 60)
        version.file_id.sudo()._audit("download", self.env._("Version %s", version.number))
        return address
