from odoo.exceptions import UserError
from odoo.tests import tagged

from .people_case import PeopleCase
from .request_case import RequestCase
from .signing_ready import sign_shown
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import DEPARTMENT_HANDOVER_CODE, DEPARTMENT_RECEIPT_CODE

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
class TestSampleLabelHandover(RequestCase, PeopleCase):
    """The handover table takes each received sample through its steps: the customer signs for it, staff print its
    label, confirm the label is attached and hand it over to every department that tests it. A handover no department
    has received is taken back."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.staff = cls.create_person("Vo Van Tai", login="tai.labels", permissions=STAFF_PERMISSIONS)
        cls.chemist = cls.create_person(
            "Nguyen Van An", cls.department, "an.labels", permissions=DEPARTMENT_PERMISSIONS
        )

    def receive(self):
        """The staff member receives the sample in good condition, which gives them the request's handover task."""
        self.as_person(self.sample, self.staff).action_receive(
            2, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )

    def tasks_of(self, code, document):
        return self.env[MODEL_TASK].search(
            [("type_id.code", "=", code), ("document_model", "=", document._name), ("document_id", "=", document.id)]
        )

    def handover_task(self):
        """The request's open department handover task, as its assignee reads it."""
        task = self.tasks_of(DEPARTMENT_HANDOVER_CODE, self.request).filtered(
            lambda task: task.status in ("assigned", "in_progress")
        )
        task.invalidate_recordset()
        return self.as_person(task, self.staff)

    def step(self):
        self.sample.invalidate_recordset()
        return self.sample.handover_step

    def bulk_buttons(self, task):
        task.invalidate_recordset()
        return task.has_labels_to_print, task.has_labels_to_attach, task.has_samples_to_hand_over

    def labelled(self):
        """The received sample, signed for by the customer, with its label printed and attached by the staff member."""
        self.receive()
        sign_shown(self.handover_for(self.sample), b"signature-bytes")
        sample = self.as_person(self.sample, self.staff)
        sample.action_print_label_step()
        sample.action_attach_label()
        return sample

    def test_the_handover_table_leads_staff_through_each_step_with_its_bulk_button(self):
        self.assertEqual(self.step(), "wait")
        self.assertEqual(self.sample.handover_departments, self.department.name)

        self.receive()
        task = self.handover_task()
        self.assertEqual((task.is_department_handover, task.handover_sample_ids), (True, self.sample))
        self.assertEqual(self.step(), "sign")
        self.assertEqual(self.bulk_buttons(task), (False, False, False))

        sign_shown(self.handover_for(self.sample), b"signature-bytes")
        self.assertEqual(self.step(), "print")
        self.assertEqual(self.bulk_buttons(task), (True, False, False))

        action = task.action_print_task_labels()
        self.assertEqual(action["report_name"], "sol_laboratory.report_sample_label")
        self.assertEqual(action["context"]["active_ids"], self.sample.ids)
        self.assertTrue(self.sample.label_printed_at)
        self.assertEqual(task.status, "in_progress")
        self.assertEqual(self.step(), "attach")
        self.assertEqual(self.bulk_buttons(task), (False, True, False))

        task.action_attach_task_labels()
        self.assertTrue(self.sample.label_attached_at)
        self.assertEqual(self.step(), "hand_over")
        self.assertEqual(self.bulk_buttons(task), (False, False, True))

        task.action_hand_over_task_samples()
        handover = self.sample.handover_ids
        self.assertEqual((handover.department_id, handover.received_at), (self.department, False))
        self.assertEqual(self.step(), "done")
        self.assertTrue(self.sample.can_take_back_handover)
        self.assertEqual(self.sample.handover_departments, self.department.name)
        self.assertEqual(task.status, "done")

    def test_a_bulk_button_without_a_sample_waiting_for_its_step_is_refused(self):
        self.receive()
        task = self.handover_task()

        with self.assertRaisesRegex(UserError, "No label is left to print"):
            task.action_print_task_labels()
        with self.assertRaisesRegex(UserError, "No printed label is waiting"):
            task.action_attach_task_labels()
        with self.assertRaisesRegex(UserError, "print and attach its label first"):
            task.action_hand_over_task_samples()
        self.assertEqual(self.step(), "sign")
        self.assertFalse(self.sample.label_printed_at)

    def test_a_label_is_attached_only_once_printed_and_a_sample_handed_over_only_once_attached(self):
        self.receive()
        sign_shown(self.handover_for(self.sample), b"signature-bytes")
        sample = self.as_person(self.sample, self.staff)

        with self.assertRaisesRegex(UserError, f"Print the label of {self.sample.code}"):
            sample.action_attach_label()
        sample.action_print_label_step()
        with self.assertRaisesRegex(UserError, f"Attach the label of {self.sample.code}"):
            sample.action_hand_over_step()

        self.assertFalse(self.sample.label_attached_at)
        self.assertFalse(self.sample.handover_ids)

    def test_reprinting_or_attaching_again_keeps_the_first_times(self):
        sample = self.labelled()
        printed_at, attached_at = self.sample.label_printed_at, self.sample.label_attached_at

        sample.action_print_label_step()
        sample.action_attach_label()

        self.assertEqual((self.sample.label_printed_at, self.sample.label_attached_at), (printed_at, attached_at))

    def test_staff_take_back_a_handover_no_department_has_received(self):
        sample = self.labelled()
        handover = sample.action_hand_over_step()
        receipt = self.tasks_of(DEPARTMENT_RECEIPT_CODE, handover)
        self.assertEqual(receipt.status, "open")
        self.assertFalse(self.handover_task())

        sample.action_take_back_handover()

        self.assertFalse(self.sample.handover_ids)
        self.assertEqual(receipt.status, "cancelled")
        self.assertFalse(self.sample.can_take_back_handover)
        self.assertEqual(self.step(), "hand_over")
        task = self.handover_task()
        self.assertEqual((task.assignee_id, task.status), (self.staff, "assigned"))

    def test_a_handover_the_department_received_is_not_taken_back(self):
        sample = self.labelled()
        handover = sample.action_hand_over_step()
        self.as_person(handover, self.chemist).action_receive()

        self.assertFalse(self.sample.can_take_back_handover)
        with self.assertRaisesRegex(UserError, "nothing is left to take back"):
            sample.action_take_back_handover()
        self.assertEqual(self.sample.handover_ids, handover)
