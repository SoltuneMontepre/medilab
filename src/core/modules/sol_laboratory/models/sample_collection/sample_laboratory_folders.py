from contextlib import suppress
from typing import TYPE_CHECKING

from psycopg2 import IntegrityError, errorcodes

from odoo import api, fields, models
from odoo.exceptions import ConcurrencyError, UserError
from odoo.fields import Domain
from odoo.tools import mute_logger

from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED, RAW_DATA, RESULT, UPLOAD_ONLY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_FOLDER,
    MODEL_LABORATORY_FOLDER_MEMBER,
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_RES_USERS,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_WORKFLOW_CONFIRMATION,
)
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleLaboratoryFoldersBase
else:
    SampleLaboratoryFoldersBase = object

# The folders creating a sample's folders adds: its raw data and its results.
SAMPLE_FOLDER_CATEGORIES = (RAW_DATA, RESULT)


# Mẫu: the sample's laboratory folders.
class SampleLaboratoryFolders(models.Model, SampleLaboratoryFoldersBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # Number of the sample's laboratory folders the user sees.
        laboratory_folder_count = fields.Integer(compute="_compute_laboratory_folder_count")
        # True while the sample lacks its raw-data or result folder, whoever can see them.
        laboratory_folders_missing = fields.Boolean(compute="_compute_laboratory_folders_missing")
        # True when the current user is allowed to create the sample's missing folders from this form.
        can_create_laboratory_folders = fields.Boolean(compute="_compute_can_create_laboratory_folders")

    @api.depends_context("uid")
    def _compute_laboratory_folder_count(self):
        folders = self.env[MODEL_LABORATORY_FOLDER]
        counts = dict(folders._read_group([("sample_id", "in", self.ids)], ["sample_id"], ["__count"]))
        for sample in self:
            sample.laboratory_folder_count = counts.get(sample, 0)

    def _compute_laboratory_folders_missing(self):
        folders = self.env[MODEL_LABORATORY_FOLDER].sudo()
        groups = folders._read_group(
            [("sample_id", "in", self.ids), ("category", "in", SAMPLE_FOLDER_CATEGORIES)], ["sample_id"], ["__count"]
        )
        complete = {sample for sample, count in groups if count == len(SAMPLE_FOLDER_CATEGORIES)}
        for sample in self:
            sample.laboratory_folders_missing = sample not in complete

    @api.depends("laboratory_folders_missing", "status")
    @api.depends_context("uid")
    def _compute_can_create_laboratory_folders(self):
        try:
            self.env[MODEL_LABORATORY_FOLDER]._check_laboratory_files_permission()
            has_permission = True
        except (UserError, LaboratoryFileError):
            has_permission = False
        for sample in self:
            sample.can_create_laboratory_folders = bool(
                has_permission
                and sample.laboratory_folders_missing
                and sample.status != "cancelled"
                and sample._creates_laboratory_folders()
            )

    def _creates_laboratory_folders(self):
        """Whether the user is the Lab Head, or the head or a person of a department that tests the sample."""
        self.ensure_one()
        departments = self.sudo()._test_departments()
        return bool(
            self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
            or self.env.user in departments.manager_id.user_id
            or self.env[MODEL_PERSON]._current().department_id in departments
        )

    def action_create_laboratory_folders(self):
        """Add the raw-data and result folders the sample does not have yet, owned by the person who creates them."""
        self.ensure_one()
        self._check_can_create_laboratory_folders()
        if self.env.context.get("review_laboratory_folders"):
            return self._review_laboratory_folders()
        self._create_laboratory_folders(self.env.user)
        return self.action_open_laboratory_folders()

    def _review_laboratory_folders(self):
        return self.env[MODEL_WORKFLOW_CONFIRMATION]._open(
            self.env._("Create Folders"),
            self.env._(
                "Create the missing Raw Data and Results folders for %(sample)s. You will own the new folders.",
                sample=self.display_name,
            ),
            sample_id=persisted_id(self),
        )

    def action_open_laboratory_folders(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("sol_laboratory.action_medilab_laboratory_folder")
        action["domain"] = [("sample_id", "=", self.id)]
        return action

    def _check_can_create_laboratory_folders(self):
        """Refuse anyone except the Lab Head and the people of a department that tests the sample, who hold the
        laboratory files permission."""
        self.env[MODEL_LABORATORY_FOLDER]._check_laboratory_files_permission()
        self.check_access("read")
        for sample in self:
            if not sample._creates_laboratory_folders():
                raise LaboratoryFileError(
                    PERMISSION_DENIED,
                    self.env._(
                        "Only the Lab Head and the people of a department that tests %s create its folders.",
                        sample.code,
                    ),
                )

    def _create_laboratory_folders(self, owner):
        """Add the raw-data and result folders each sample does not have yet and return them: owned by the owner,
        upload-only and without sync rules, so every file is synced. They are named after the lab code only, which
        testers see. Two creations at once make one folder of each category: the second one's creation fails on the
        unique key and Odoo runs its request again, which finds the folders."""
        folders = self.env[MODEL_LABORATORY_FOLDER].sudo()
        created = folders.browse()
        for sample in self.sudo():
            existing = set(folders.search([("sample_id", "=", sample.id)]).mapped("category"))
            for category in SAMPLE_FOLDER_CATEGORIES:
                if category in existing:
                    continue
                root = f"{sample.code}-{category}"
                if folders.search_count([("owner_id", "=", owner.id), ("root", "=", root)], limit=1):
                    raise UserError(
                        self.env._("%(owner)s already has a folder named %(root)s.", owner=owner.name, root=root)
                    )
                created |= sample._create_laboratory_folder(
                    {
                        "name": in_every_language(
                            self.env,
                            lambda lang, sample=sample, category=category: (
                                f"{sample.code} {self._folder_category_label(category, lang)}"
                            ),
                        ),
                        "root": root,
                        "owner_id": owner.id,
                        "sample_id": sample.id,
                        "category": category,
                        "sync_mode": UPLOAD_ONLY,
                    }
                )
        return created.with_env(self.env)

    @api.model
    def _folder_category_label(self, category, lang):
        """The name of a folder category in the language."""
        field = self.env[MODEL_LABORATORY_FOLDER]._fields["category"]
        return dict(field._description_selection(self.with_context(lang=lang).env))[category]

    @api.model
    def _follow_assignment(self, tasks):
        """Give the person each testing task is assigned to the raw-data and result folders of its sample. The folders
        the sample lacks are created first, owned by the head of the task's department, or by the person when the
        department has no head who can use laboratory files. A person who cannot use them is passed over, and so is an
        archived folder, so assigning a task never fails on them."""
        tasks = tasks.sudo().filtered_domain(self.env[MODEL_TASK]._testing_domain()).filtered("assignee_id")
        members = self.env[MODEL_LABORATORY_FOLDER_MEMBER].sudo()
        people = tasks.assignee_id.user_id | tasks.department_id.manager_id.user_id
        eligible = self.env[MODEL_RES_USERS].sudo().search(Domain("id", "in", people.ids) & members._eligible_domain())
        folders = self.env[MODEL_LABORATORY_FOLDER].sudo()
        for task in tasks:
            sample = self.env[MODEL_SAMPLE_TEST].sudo().browse(task.document_id).sample_id
            person = task.assignee_id.user_id & eligible
            owner = (task.department_id.manager_id.user_id & eligible) or person
            if owner:
                # A name the owner already uses for another folder is refused; Create Folders on the sample says so.
                with suppress(UserError), self.env.cr.savepoint():
                    sample._create_laboratory_folders(owner)
            if not person:
                continue
            shared = folders.search(
                [
                    ("sample_id", "=", sample.id),
                    ("category", "in", SAMPLE_FOLDER_CATEGORIES),
                    ("archived_at", "=", False),
                ]
            )
            for folder in shared:
                folder._add_member(person.id)

    def _create_laboratory_folder(self, vals):
        try:
            with self.env.cr.savepoint(), mute_logger("odoo.sql_db"):
                return self.env[MODEL_LABORATORY_FOLDER].sudo().create(vals)
        except IntegrityError as error:
            if error.pgcode != errorcodes.UNIQUE_VIOLATION:
                raise
            # Committed by a transaction this one cannot see; ConcurrencyError is what Odoo's request retrying retries.
            raise ConcurrencyError(
                self.env._("Another person created the folders of %s meanwhile; this is run again.", self.code)
            ) from error
