from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .laboratory_files_case import LaboratoryFilesCase
from odoo.addons.sol_laboratory.constants.laboratory_files import RETENTION_METADATA_CONTEXT
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_FOLDER, MODEL_SCHEDULED_JOB, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import RETENTION_REVIEW_ACTION


@tagged("post_install", "-at_install")
class TestLaboratoryFolderRetentionTask(LaboratoryFilesCase):
    """The daily retention job gives the administrators a task to review each folder it flags, done once one of them
    approves the removal of its content."""

    def expire(self, folder):
        folder.with_user(self.administrator).write(
            {
                "archived_at": fields.Datetime.now(),
                "retention_until": fields.Date.context_today(folder) - timedelta(days=1),
            }
        )
        self.env.invalidate_all()

    def flag_due_folders(self):
        self.env[MODEL_SCHEDULED_JOB]._run_key("laboratory_folder.retention_review")
        self.env.invalidate_all()

    def review_tasks(self, folder):
        return self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_LABORATORY_FOLDER),
                ("document_id", "=", folder.id),
                ("action", "=", RETENTION_REVIEW_ACTION),
            ]
        )

    def test_flagging_a_folder_queues_one_review_task_for_the_administrators(self):
        self.expire(self.folder)

        self.flag_due_folders()
        self.flag_due_folders()

        task = self.review_tasks(self.folder)
        self.assertEqual(len(task), 1)
        self.assertEqual(
            (task.type_id.code, task.type_id.route, task.status), ("folder_retention_review", "administrator", "open")
        )
        self.assertFalse(task.department_id)
        self.assertTrue(task.deadline)

    def test_approving_the_removal_closes_the_review_task(self):
        self.expire(self.folder)
        self.flag_due_folders()

        self.folder.with_user(self.administrator).action_approve_retention_removal()

        self.assertEqual(self.review_tasks(self.folder).status, "done")

    def test_a_flagged_folder_without_a_review_task_gets_one_once(self):
        self.expire(self.folder)
        self.folder.with_context(**{RETENTION_METADATA_CONTEXT: True}).write({"retention_review_required": True})
        folders = self.env[MODEL_LABORATORY_FOLDER]

        folders._open_missing_retention_review_tasks()
        folders._open_missing_retention_review_tasks()

        self.assertEqual(len(self.review_tasks(self.folder)), 1)
