from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_ROLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_SCAN,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_QUEUED
from odoo.addons.sol_laboratory.constants.tasks import (
    DEPARTMENT_HANDOVER_CODE,
    DEPARTMENT_RECEIPT_CODE,
    SAMPLE_TEST_CODE,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id

# What sample delivery staff may do in the central store, as the demo staff may.
STAFF_PERMISSIONS = (
    "test_request_read_all",
    "sample_read_all",
    "sample_edit_all",
    "sample_handover_read_all",
    "sample_handover_create_all",
)
# What a person of a department needs to record that it received a sample.
DEPARTMENT_PERMISSIONS = (
    "sample_read_all",
    "sample_handover_read_own_department",
    "sample_handover_edit_own_department",
)


@tagged("post_install", "-at_install")
class TestHandoverTasks(RequestCase):
    """Every step of sample reception and handover that waits on a person is a task: the person who received the
    samples hands them over to their departments, and each department records their receipt. The people of a queue are
    told when a task waits in it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.staff = cls.person("Vo Van Tai", "tai.tasks", STAFF_PERMISSIONS)
        cls.head = cls.person("Le Thi Hoa", "hoa.tasks", DEPARTMENT_PERMISSIONS, cls.department)
        cls.chemist = cls.person("Nguyen Van An", "an.tasks", DEPARTMENT_PERMISSIONS, cls.department)
        cls.outsider = cls.person("Tran Van Binh", "binh.tasks", STAFF_PERMISSIONS)

    @classmethod
    def person(cls, name, login, permissions, department=None):
        return cls.env[MODEL_PERSON].create(
            {
                "name": name,
                "login": login,
                "department_id": department.id if department else False,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
                            for code in permissions
                        ]
                    )
                ],
            }
        )

    def receive(self, sample=None):
        sample = sample or self.sample
        sample.with_user(self.staff.user_id).action_receive(
            2, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )
        return sample

    def hand_over_as_staff(self, sample=None):
        sample = sample or self.sample
        sample._mark_labels_printed()
        return self.env[MODEL_SAMPLE_HANDOVER].with_user(self.staff.user_id).hand_over(sample.ids, self.department.id)

    def tasks_of(self, code, document):
        return self.env[MODEL_TASK].search(
            [("type_id.code", "=", code), ("document_model", "=", document._name), ("document_id", "=", document.id)]
        )

    def queue_notices(self, task, person):
        return self.env[MODEL_MAIL_MESSAGE].search_count(
            [
                ("model", "=", MODEL_TASK),
                ("res_id", "=", task.id),
                ("subtype_id.code", "=", EVENT_TASK_QUEUED),
                ("notification_ids.res_partner_id", "=", person.user_id.partner_id.id),
            ]
        )

    def test_receiving_samples_gives_the_receiver_a_task_to_hand_them_over(self):
        self.receive()

        task = self.tasks_of(DEPARTMENT_HANDOVER_CODE, self.request)
        self.assertEqual(len(task), 1)
        self.assertEqual((task.assignee_id, task.status), (self.staff, "assigned"))
        self.assertTrue(task.deadline)
        action = task.with_user(self.staff.user_id).action_open_document()
        self.assertEqual(action["res_model"], MODEL_SAMPLE)
        domain = action["domain"]
        assert isinstance(domain, list)
        self.assertEqual(self.env[MODEL_SAMPLE].search(domain), self.sample)

    def test_the_handover_task_is_done_once_every_received_sample_is_handed_over(self):
        second = self.env[MODEL_SAMPLE].create(
            {
                "request_id": self.request.id,
                "customer_sample_name": "Lavie bottled water 500 mL",
                "sample_type_id": self.sample_type.id,
                "physical_state": "liquid",
                "test_ids": [Command.create({"parameter_id": self.parameter.id})],
            }
        )
        self.receive()
        self.receive(second)
        task = self.tasks_of(DEPARTMENT_HANDOVER_CODE, self.request)
        self.assertEqual(len(task), 1)

        self.hand_over_as_staff()
        self.assertEqual(task.status, "assigned")
        self.hand_over_as_staff(second)

        self.assertEqual(task.status, "done")

    def test_handing_a_sample_over_queues_a_receipt_task_and_tells_the_department(self):
        self.receive()
        handover = self.hand_over_as_staff()

        task = self.tasks_of(DEPARTMENT_RECEIPT_CODE, handover)
        self.assertEqual(len(task), 1)
        self.assertEqual(
            (task.department_id, task.assignee_id, task.status), (self.department, self.env[MODEL_PERSON], "open")
        )
        self.assertTrue(task.with_user(self.head.user_id).in_my_queue)
        self.assertEqual(self.queue_notices(task, self.head), 1)
        self.assertEqual(self.queue_notices(task, self.chemist), 1)
        self.assertEqual(self.queue_notices(task, self.staff), 0)
        self.assertEqual(self.queue_notices(task, self.outsider), 0)

    def test_the_department_receives_the_sample_from_its_task(self):
        self.receive()
        handover = self.hand_over_as_staff()
        task = self.tasks_of(DEPARTMENT_RECEIPT_CODE, handover)

        task.with_user(self.head.user_id).action_claim()
        action = task.with_user(self.head.user_id).action_open_document()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_SAMPLE_HANDOVER, handover.id))
        own = handover.with_user(self.head.user_id)
        self.assertTrue(own.can_receive)
        own.action_receive()

        self.assertEqual((handover.status, handover.received_by_id), ("received", self.head))
        self.assertEqual(self.sample.status, "in_department")
        self.assertEqual(task.status, "done")
        self.assertFalse(own.can_receive)
        self.assertTrue(self.tasks_of(SAMPLE_TEST_CODE, self.sample.test_ids))

    def test_scanning_the_label_also_ends_the_receipt_task(self):
        self.receive()
        handover = self.hand_over_as_staff()
        task = self.tasks_of(DEPARTMENT_RECEIPT_CODE, handover)

        self.env[MODEL_SAMPLE_HANDOVER].with_user(self.chemist.user_id).receive_by_label(self.sample.code)

        self.assertEqual(task.status, "done")

    def test_only_a_person_of_the_department_receives_a_handover(self):
        self.receive()
        handover = self.hand_over_as_staff()

        self.assertFalse(handover.with_user(self.outsider.user_id).can_receive)
        with self.assertRaisesRegex(UserError, "Only a person of"):
            handover.with_user(self.outsider.user_id).action_receive()
        self.assertEqual(handover.status, "delivering")

    def test_scanning_a_label_the_department_already_received_warns(self):
        self.receive()
        self.hand_over_as_staff()
        scans = self.env[MODEL_SAMPLE_SCAN].with_user(self.head.user_id)

        first = scans.create({"code": self.sample.code}).action_confirm()
        again = scans.create({"code": self.sample.code}).action_confirm()

        self.assertEqual(first["params"]["type"], "success")
        self.assertEqual(again["params"]["type"], "warning")
        self.assertIn("already received", again["params"]["message"])
        self.assertIn(self.head.name, again["params"]["message"])

    def test_a_task_put_in_a_role_queue_tells_the_role_holders_but_not_the_person_who_queued_it(self):
        role = self.env[MODEL_ROLE].create({"code": "courier", "name": "Couriers"})
        courier = self.person("Pham Van Giao", "giao.tasks", ())
        courier.role_ids = [Command.link(persisted_id(role))]
        self.staff.role_ids = [Command.link(persisted_id(role))]
        task_type = self.env[MODEL_TASK_TYPE].create(
            {
                "code": "courier_run",
                "name": "Courier run",
                "trigger": "courier_due",
                "route": "role",
                "role_id": role.id,
            }
        )

        task = self.env[MODEL_TASK].with_user(self.staff.user_id)._create_for_event("courier_due")

        self.assertEqual(task.type_id, task_type)
        self.assertEqual(self.queue_notices(task, courier), 1)
        self.assertEqual(self.queue_notices(task, self.staff), 0)

    def test_a_testing_task_tells_nobody_of_its_queue(self):
        self.receive()
        self.hand_over_as_staff()
        self.env[MODEL_SAMPLE_HANDOVER].with_user(self.head.user_id).receive_by_label(self.sample.code)

        task = self.tasks_of(SAMPLE_TEST_CODE, self.sample.test_ids)
        self.assertTrue(task)
        self.assertEqual(self.queue_notices(task, self.chemist), 0)

    def test_cancelling_the_request_cancels_the_receipt_task(self):
        self.receive()
        task = self.tasks_of(DEPARTMENT_RECEIPT_CODE, self.hand_over_as_staff())

        self.request.action_cancel()

        self.assertEqual(task.status, "cancelled")

    def test_cancelling_the_tests_the_department_does_cancels_its_receipt_task(self):
        self.receive()
        task = self.tasks_of(DEPARTMENT_RECEIPT_CODE, self.hand_over_as_staff())

        self.sample.test_ids._cancel()

        self.assertEqual(task.status, "cancelled")

    def test_a_receipt_task_left_open_for_cancelled_tests_is_cancelled(self):
        self.receive()
        handover = self.hand_over_as_staff()
        task = self.tasks_of(DEPARTMENT_RECEIPT_CODE, handover)
        self.sample.test_ids.status = "cancelled"
        self.assertEqual(task.status, "open")

        self.env[MODEL_SAMPLE_HANDOVER]._cancel_stuck_receipt_tasks()

        self.assertEqual(task.status, "cancelled")
