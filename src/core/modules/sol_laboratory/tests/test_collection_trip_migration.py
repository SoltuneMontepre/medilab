from pathlib import Path

from odoo.fields import Command
from odoo.modules.module import load_script
from odoo.tests import tagged

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, make_ready, sign_shown
from .test_collection_trip import STAFF_PERMISSIONS
from odoo.addons.sol_laboratory.constants.models import MODEL_PERMISSION, MODEL_PERSON, MODEL_TASK
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.80.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestCollectionTripMigration(RequestCase):
    """Two collections marked done before their samples arrived: one whose customer signed the handover record, one
    whose samples were never handed over."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        permissions = [
            persisted_id(reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
            for code in STAFF_PERMISSIONS
        ]
        cls.staff = make_ready(
            cls.env[MODEL_PERSON].create(
                {"name": "Le Thi Lan", "login": "lan.mig", "permission_ids": [Command.set(permissions)]}
            )
        )
        cls.second = cls.create_request()
        cls.second.action_confirm()
        cls.signed_task, cls.unsigned_task = (
            cls.env[MODEL_TASK].create(
                {
                    "type_id": cls.env.ref("sol_laboratory.task_type_sample_collection").id,
                    "name": f"Collect {request.code}",
                    "assignee_id": cls.staff.id,
                    "document_model": request._name,
                    "document_id": request.id,
                }
            )
            for request in (cls.request, cls.second)
        )
        for task in (cls.signed_task, cls.unsigned_task):
            task.with_user(cls.staff.user_id).action_start()
        record = cls.signed_task._trip_record()
        record.sample_ids.filtered(lambda line: line.sample_id == cls.sample).write(
            {
                "physical_state": "liquid",
                "packaging_type_id": cls.env.ref("sol_laboratory.packaging_type_bottle").id,
                "condition": "good",
            }
        )
        sign_shown(record.with_user(cls.staff.user_id), SIGNATURE_PNG)
        # What finishing a collection left before its arrival was required.
        cls.env.cr.execute(
            "UPDATE medilab_task SET status = 'done', done_at = now() WHERE id IN %s",
            [(cls.signed_task.id, cls.unsigned_task.id)],
        )
        cls.env.invalidate_all()

    def migrate(self):
        # The script reads the tables directly, as an upgrade reads what earlier transactions committed.
        self.env.flush_all()
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.79.0")
        self.env.invalidate_all()

    def test_the_collection_of_signed_samples_opens_again_for_their_arrival(self):
        self.migrate()

        self.assertEqual((self.signed_task.status, self.signed_task.done_at), ("in_progress", False))
        self.assertEqual(self.sample.status, "collecting")
        self.assertTrue(self.request.with_user(self.staff.user_id).can_confirm_collection_arrival)

    def test_samples_never_handed_over_wait_for_another_collection(self):
        self.migrate()

        self.assertEqual(self.unsigned_task.status, "done")
        self.assertEqual(self.second.sample_ids.mapped("status"), ["expected"])

    def test_running_it_again_changes_nothing(self):
        self.migrate()
        self.signed_task.with_user(self.staff.user_id).action_confirm_arrival()
        self.migrate()

        self.assertEqual(self.signed_task.status, "done")
        self.assertEqual(self.sample.status, "received")
