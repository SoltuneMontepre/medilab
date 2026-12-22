from datetime import timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_TASK, MODEL_TASK_TYPE
from odoo.addons.sol_laboratory.constants.tasks import REQUEST_RECOLLECTION_ACTION, SAMPLE_COLLECTION_CODE

RECOLLECTION_TYPE = "sol_laboratory.task_type_recollection_request"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestRecollectionRequestTask(DispatchCase):
    """A new sample arrives insufficient, or the delivery of the lead test's sample to the northern subcontractor
    fails; the head of the department asks for the sample again in a task."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.grant(cls.head, "sample.read.all", "sample.edit.all")
        cls.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_COLLECTION_CODE)]).write(
            {"route": "role", "role_id": cls.delivery_role.id}
        )
        cls.bottle = cls.env.ref("sol_laboratory.packaging_type_bottle")

    def insufficient(self):
        """A new sample received at the counter in one bottle, too little to test."""
        request = self.create_request()
        request.action_confirm()
        sample = request.sample_ids
        staff = self.env.ref("sol_laboratory.person_administrator")
        self.as_person(sample, staff).action_receive(1, self.bottle, "insufficient")
        return sample

    def failed_delivery(self):
        dispatch = self.send_dispatch(self.outsource())
        self.as_person(dispatch, self.head).action_cancel()
        return dispatch

    def recollection_tasks(self, sample):
        return self.env[MODEL_TASK].search(
            [
                ("type_id", "=", self.env.ref(RECOLLECTION_TYPE).id),
                ("document_model", "=", MODEL_SAMPLE),
                ("document_id", "=", sample.id),
            ]
        )

    def test_an_insufficient_sample_gives_the_head_a_task_that_asking_for_it_again_ends(self):
        sample = self.insufficient()

        task = self.recollection_tasks(sample)
        self.assertEqual(len(task), 1)
        self.assertEqual(
            (task.department_id, task.assignee_id, task.status, task.action),
            (self.department, self.head, "assigned", REQUEST_RECOLLECTION_ACTION),
        )
        self.assertEqual(task.deadline, MONDAY + timedelta(hours=24))
        action = task.with_user(self.head.user_id).action_open_document()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_SAMPLE, sample.id))

        self.as_person(sample, self.head).action_request_recollection()

        self.assertEqual(task.status, "done")

    def test_more_of_the_sample_cancels_the_task(self):
        sample = self.insufficient()

        self.as_person(sample, self.head).action_receive_more(1, self.bottle)

        self.assertEqual((sample.status, self.recollection_tasks(sample).status), ("received", "cancelled"))

    def test_cancelling_the_request_cancels_the_task(self):
        sample = self.insufficient()

        sample.request_id.action_cancel()

        self.assertEqual((sample.status, self.recollection_tasks(sample).status), ("cancelled", "cancelled"))

    def test_a_failed_delivery_gives_the_head_a_task_that_asking_for_the_sample_again_ends(self):
        self.failed_delivery()

        task = self.recollection_tasks(self.sample)
        self.assertEqual((len(task), task.department_id, task.assignee_id), (1, self.department, self.head))

        self.as_person(self.sample, self.head).action_request_recollection()

        self.assertEqual(task.status, "done")

    def test_a_new_dispatch_of_the_test_cancels_the_task(self):
        self.failed_delivery()

        self.as_person(self.test, self.head).action_new_dispatch()

        self.assertEqual(self.recollection_tasks(self.sample).status, "cancelled")

    def test_a_dispatch_cancelled_before_it_is_sent_needs_no_task(self):
        self.as_person(self.outsource(), self.head).action_cancel()

        self.assertFalse(self.recollection_tasks(self.sample))

    def test_samples_already_waiting_get_their_tasks_once(self):
        held = self.insufficient()
        self.failed_delivery()
        (self.recollection_tasks(held) | self.recollection_tasks(self.sample)).unlink()

        self.env[MODEL_SAMPLE]._open_missing_recollection_tasks()
        self.env[MODEL_SAMPLE]._open_missing_recollection_tasks()

        self.assertEqual((len(self.recollection_tasks(held)), len(self.recollection_tasks(self.sample))), (1, 1))
