from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.laboratory_files import (
    FILE_READ,
    FOLDER_WRITE,
    NOT_FOUND,
    RAW_DATA,
    RESULT,
    WORKING,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_DEVICE,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_LABORATORY_FOLDER,
    MODEL_LABORATORY_UPLOAD,
    MODEL_MACHINE_BOOKING,
    MODEL_SAMPLE,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.xml_ids import LABORATORY_FILES_GROUP
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.laboratory_paths import normal_text, path_key
from odoo.addons.sol_laboratory.services.pdf_viewer_page import file_viewer_path

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultFilesBase
else:
    TestResultFilesBase = object

# The categories of a sample's folders whose files a result's form lists.
DRIVE_FOLDER_CATEGORIES = (RAW_DATA, WORKING, RESULT)


def _may_write(folder):
    """Whether the user may add versions to the folder, read with full rights."""
    try:
        folder.sudo(False)._check_folder_access(FOLDER_WRITE)
    except LaboratoryFileError:
        return False
    return True


# Kết Quả Thử Nghiệm: the files of the sample's raw-data and result folders on a result's form, uploading one from the
# browser, and the file versions linked to the result.
class TestResultFiles(models.Model, TestResultFilesBase):
    _inherit = MODEL_TEST_RESULT

    if not TYPE_CHECKING:
        # The versions of the sample's raw-data and result files the result rests on, linked while it is a draft.
        file_version_ids = fields.Many2many(
            MODEL_LABORATORY_FILE_VERSION,
            "medilab_test_result_file_version_rel",
            "result_id",
            "version_id",
            string="Linked Files",
            copy=False,
            groups=LABORATORY_FILES_GROUP,
        )
        # The sample's raw-data and result folders the user may upload to.
        upload_folder_ids = fields.Many2many(
            MODEL_LABORATORY_FOLDER,
            compute="_compute_sample_files",
            string="Upload Folders",
            groups=LABORATORY_FILES_GROUP,
        )

        # True when the user may create the sample's raw-data and result folders that it still lacks.
        can_create_sample_folders = fields.Boolean(
            compute="_compute_can_create_sample_folders", groups=LABORATORY_FILES_GROUP
        )
        # True when the user is the Lab Head and may join the sample's folders they are not a member of.
        can_join_sample_folders = fields.Boolean(
            compute="_compute_can_join_sample_folders", groups=LABORATORY_FILES_GROUP
        )

    @api.depends("sample_id.can_create_laboratory_folders")
    @api.depends_context("uid")
    def _compute_can_create_sample_folders(self):
        for result in self:
            result.can_create_sample_folders = result.sample_id.can_create_laboratory_folders

    @api.depends("sample_id")
    @api.depends_context("uid")
    def _compute_can_join_sample_folders(self):
        for result in self:
            result.can_join_sample_folders = bool(self._lab_head_folders_to_join(result.sample_id))

    @api.model
    def _lab_head_folders_to_join(self, sample):
        """The sample's open raw-data, working and result folders the Lab Head is not a member of yet; none for anyone else."""
        folders = self.env[MODEL_LABORATORY_FOLDER]
        if not sample or not self.env[MODEL_MACHINE_BOOKING]._is_lab_head():
            return folders
        try:
            folders._check_laboratory_files_permission()
        except (UserError, LaboratoryFileError):
            return folders
        return folders.sudo().search(
            [
                ("sample_id", "=", sample.id),
                ("category", "in", DRIVE_FOLDER_CATEGORIES),
                ("archived_at", "=", False),
                ("member_ids", "not any", [("user_id", "=", self.env.uid)]),
            ]
        )

    @api.model
    def join_sample_folders(self, sample_id):
        """Make the Lab Head a member of the sample's raw-data, working and result folders, to upload the proofs of a result."""
        sample = self.env[MODEL_SAMPLE].browse(sample_id)
        sample.check_access("read")
        for folder in self._lab_head_folders_to_join(sample):
            folder._add_member(self.env.uid)

    @api.model
    def sample_drive(self, sample_id):
        """The sample's raw-data, working and result folders the user works in, with the files that have a current version, for
        the result form's file browser."""
        folders = self.new({"sample_id": sample_id})._sample_folders()
        return {
            "folders": [
                {
                    "id": folder.id,
                    "name": folder.display_name,
                    "category": folder.category,
                    "can_write": _may_write(folder),
                }
                for folder in folders
            ],
            "files": [
                {
                    "id": file.id,
                    "folder_id": file.folder_id.id,
                    "path": file.path,
                    "size": file.current_version_id.size,
                    "size_display": file.current_size_display,
                    "number": file.current_number,
                    "user": file.current_user_id.name,
                    "saved": fields.Datetime.to_string(file.write_date),
                    "version_id": file.current_version_id.id,
                    "can_edit_online": file.can_edit_online,
                    "view_url": file_viewer_path(file.id) if file._is_viewed_online() else False,
                }
                for file in folders.file_ids.filtered("current_version_id")
            ],
        }

    @api.model
    def file_address(self, file_id):
        """The presigned address of the current version of a file of the sample's folders, to show or download it."""
        file = self.env[MODEL_LABORATORY_FILE].browse(file_id).exists()
        file._check_file_access(FILE_READ)
        address, _expires_at = file._download_address(file.sudo().current_version_id)
        return address

    @api.model
    def create_sample_folders(self, sample_id):
        """Create the raw-data and result folders the sample lacks, for the user to upload into."""
        self.env[MODEL_SAMPLE].browse(sample_id).action_create_laboratory_folders()

    @api.depends("sample_id")
    @api.depends_context("uid")
    def _compute_sample_files(self):
        for result in self:
            folders = result._sample_folders()
            result.upload_folder_ids = folders.filtered(_may_write)

    def _sample_folders(self):
        """The sample's raw-data, working and result folders the user works in, with full rights."""
        self.ensure_one()
        if not self.sample_id:
            return self.env[MODEL_LABORATORY_FOLDER]
        folders = self.env[MODEL_LABORATORY_FOLDER]
        domain = (
            Domain("sample_id", "=", self.sample_id.id)
            & Domain("category", "in", DRIVE_FOLDER_CATEGORIES)
            & folders._accessible_domain()
        )
        return folders.sudo().search(domain)

    @api.constrains("file_version_ids")
    def _check_file_versions(self):
        for result in self.sudo():
            versions = result.file_version_ids
            if any(
                version.folder_id.sample_id != result.sample_id
                or version.folder_id.category not in DRIVE_FOLDER_CATEGORIES
                for version in versions
            ):
                raise ValidationError(self.env._("A result links only files of its sample's folders."))

    def write(self, vals):
        if "file_version_ids" in vals and any(result.status != STATE_NONE for result in self):
            raise UserError(self.env._("Only a draft result's files are linked or unlinked."))
        return super().write(vals)

    def _link_file_version(self, version):
        """Link the version to the draft result, as the user, who must be able to change the result."""
        self.ensure_one()
        self.check_access("write")
        self.write({"file_version_ids": [fields.Command.link(version.id)]})

    def _upload_folder(self, folder_id):
        self.ensure_one()
        folder = self.upload_folder_ids.filtered(lambda row: row.id == folder_id)
        if not folder:
            raise LaboratoryFileError(
                NOT_FOUND, self.env._("This laboratory folder does not exist or you do not have access to it.")
            )
        return folder.with_env(self.env)

    def _own_upload(self, upload_id):
        """The user's own browser upload of the id, to one of the result's upload folders."""
        self.ensure_one()
        upload = self.env[MODEL_LABORATORY_UPLOAD].sudo().browse(upload_id).exists()
        if (
            not upload
            or upload.device_id
            or upload.user_id != self.env.user
            or upload.folder_id not in self.sudo().upload_folder_ids
        ):
            raise LaboratoryFileError(
                NOT_FOUND, self.env._("This upload does not exist or you do not have access to it.")
            )
        return upload.with_env(self.env)

    def prepare_file_upload(self, folder_id, path, size, sha256):
        """Prepare the upload of a file chosen in the browser into one of the sample's folders, as a new version of the
        file at the path or a new file. Its bytes go straight to the bucket, in the parts the answer counts."""
        self.ensure_one()
        folder = self._upload_folder(folder_id)
        path = normal_text(path)
        file = (
            self.env[MODEL_LABORATORY_FILE]
            .sudo()
            .search([("folder_id", "=", folder.id), ("path_key", "=", path_key(path))], limit=1)
        )
        upload = self.env[MODEL_LABORATORY_UPLOAD]._prepare(
            self.env[MODEL_LABORATORY_DEVICE], folder, path, size, sha256, file.current_version_id.id, None
        )
        return upload._browser_values()

    def file_upload_parts(self, upload_id, part_numbers):
        """The presigned addresses that put the parts of the numbers of the user's upload."""
        addresses, _expires_at = self._own_upload(upload_id)._part_addresses(part_numbers)
        return [{"number": number, "url": url} for number, url in addresses]

    def finalize_file_upload(self, upload_id):
        """Finalize the user's upload once every part is put; the server then verifies and stores it."""
        upload = self._own_upload(upload_id)
        upload._finalize()
        return upload._browser_values()

    def file_upload_status(self, upload_id):
        """Where the user's upload stands."""
        return self._own_upload(upload_id)._browser_values()
