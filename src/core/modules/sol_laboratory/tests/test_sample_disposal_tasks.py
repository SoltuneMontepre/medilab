from datetime import timedelta

from odoo import fields
from odoo.fields import Command
from odoo.tests import tagged

from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SCHEDULED_JOB,
    MODEL_TASK,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_RETENTION_CODE


@tagged("post_install", "-at_install")
class TestSampleDisposalTasks(RequestCase):
    """The daily retention job gives the department that keeps a sample one to-do to dispose of it: a kept sample whose
    retention ends soon or has ended, a reported sample that is not kept, and a cancelled sample that reached the
    laboratory."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = cls.env.ref("sol_laboratory.person_administrator")
        cls.today = cls.env[MODEL_SAMPLE]._company_today()

    def remind(self):
        self.env[MODEL_SCHEDULED_JOB]._run_key("sample.retention.reminders")

    def disposal_tasks(self, samples):
        return self.env[MODEL_TASK].search(
            [
                ("type_id.code", "=", SAMPLE_RETENTION_CODE),
                ("document_model", "=", MODEL_SAMPLE),
                ("document_id", "in", samples.ids),
            ]
        )

    def test_a_reported_sample_that_is_not_kept_gets_one_to_do_until_it_is_disposed_of(self):
        self.sample.status = "reported"
        created = fields.Datetime.now()

        self.remind()
        self.remind()

        task = self.disposal_tasks(self.sample)
        self.assertEqual(len(task), 1)
        self.assertEqual((task.department_id, task.status), (self.department, "open"))
        self.assertAlmostEqual(task.deadline, created + timedelta(hours=24), delta=timedelta(minutes=5))
        self.sample.with_user(self.staff.user_id).action_dispose("Poured away")
        self.assertEqual(task.status, "done")

    def test_a_kept_sample_is_due_on_the_last_day_of_its_retention(self):
        until = self.today + timedelta(days=3)
        self.sample.write({"status": "retained", "retained_until": until})

        self.remind()

        self.assertEqual(
            self.disposal_tasks(self.sample).deadline, self.env[MODEL_SAMPLE]._company_datetime(until, 23, 59)
        )

    def test_a_cancelled_sample_gets_a_to_do_only_once_it_reached_the_laboratory(self):
        self.sample.write({"status": "cancelled", "condition": "good"})
        never_arrived = self.create_request().sample_ids
        never_arrived.status = "cancelled"

        self.remind()

        self.assertEqual(self.disposal_tasks(self.sample | never_arrived).mapped("document_id"), [self.sample.id])

    def test_a_sample_no_testing_department_keeps_goes_to_the_department_of_its_receiver(self):
        reception = self.env[MODEL_DEPARTMENT].create({"name": "Sample reception"})
        receiver = self.env[MODEL_PERSON].create(
            {"name": "Pham Van Nhan", "login": "nhan.pham", "department_id": reception.id}
        )
        sample = (
            self.env[MODEL_TEST_REQUEST]
            .create(
                {
                    "customer_id": self.customer.id,
                    "committed_date": "2026-10-20",
                    "sample_ids": [
                        Command.create(
                            {
                                "customer_sample_name": "Spare bottle",
                                "sample_type_id": self.sample_type.id,
                                "physical_state": "liquid",
                            }
                        )
                    ],
                }
            )
            .sample_ids
        )
        sample.write({"status": "cancelled", "condition": "good", "received_by_id": receiver.id})

        self.remind()

        self.assertEqual(self.disposal_tasks(sample).department_id, reception)
