from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from odoo.addons.sol_laboratory.constants.approvals import PURPOSE_CHANGE_REQUEST
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_APPROVAL_LEVEL,
    MODEL_MAIL_MESSAGE,
    MODEL_ROLE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.tasks import SIGNING_ACTION

END_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.122.0" / "end-migrate.py"
APPROVAL_TYPE = "sol_laboratory.task_type_change_request_approval"
ASSIGNED_EVENT = "sol_laboratory.event_task_assigned"
QUEUED_EVENT = "sol_laboratory.event_task_queued"


@tagged("post_install", "-at_install")
class TestChangeRequestApprovalTask(ChangeRequestCase):
    """A change request waits for its chain in a task of the role whose level signs it next."""

    def approval_tasks(self, request):
        """The change request's open approval tasks."""
        return self.env[MODEL_TASK]._system_tasks_of(request, SIGNING_ACTION)

    def first_level(self, document_model=MODEL_TEST_RESULT):
        chain = self.approval_chain(document_model, (), PURPOSE_CHANGE_REQUEST)
        return chain.level_ids.sorted("sequence")[:1]

    def add_level(self, role=None):
        """A last level of the result change-request chain, signed by a quality manager who holds its role, a new one
        unless given."""
        chain = self.approval_chain(MODEL_TEST_RESULT, (), PURPOSE_CHANGE_REQUEST)
        role = role or self.env[MODEL_ROLE].create({"code": "qa_final_changes", "name": "Quality manager"})
        self.env[MODEL_APPROVAL_LEVEL].create(
            {"chain_id": chain.id, "sequence": 90, "name": "Quality manager", "role_id": role.id, "can_reject": True}
        )
        manager = self.create_person("Le Van Minh", login="minh.le", roles=role)
        self.grant(manager, "change_request.read.all", "change_request.sign.all")
        return role, manager

    def notices(self, task, event):
        """The messages of the event telling people of the task."""
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("model", "=", MODEL_TASK), ("res_id", "=", task.id), ("subtype_id", "=", self.env.ref(event).id)]
        )

    def migrate(self):
        load_script(str(END_MIGRATE), "end_migrate").migrate(self.env.cr, "20.0.1.121.0")
        self.env.invalidate_all()

    def test_raising_a_correction_puts_a_task_in_the_queue_of_its_first_level(self):
        request = self.raise_on(self.complete())

        task = self.approval_tasks(request)
        self.assertEqual(len(task), 1)
        self.assertEqual((task.type_id, task.action), (self.env.ref(APPROVAL_TYPE), SIGNING_ACTION))
        self.assertEqual((task.role_id, task.status), (self.first_level().role_id, "open"))
        self.assertEqual(task.note, request.requested_change)
        self.assertEqual(task.test_request_id, self.request)
        self.assertTrue(self.as_person(task, self.lab_head).in_my_queue)

    def test_the_sole_lab_head_is_given_the_task_and_told_of_it(self):
        role = self.sole_lab_head(self.lab_head)
        level = self.first_level()
        if level.role_id != role:
            level.role_id = role
        self.lab_head.user_id.notification_type = "inbox"

        task = self.approval_tasks(self.raise_on(self.complete()))

        self.assertEqual((task.role_id, task.assignee_id, task.status), (role, self.lab_head, "assigned"))
        self.assertEqual(
            self.notices(task, ASSIGNED_EVENT).notification_ids.res_partner_id, self.lab_head.user_id.partner_id
        )

    def test_signing_the_request_gives_its_task_to_the_signer_as_done(self):
        request = self.raise_on(self.complete())
        task = self.approval_tasks(request)

        self.sign(request)

        self.assertEqual(request.status, "applied")
        self.assertEqual((task.status, task.assignee_id), ("done", self.lab_head))
        self.assertFalse(self.approval_tasks(request))

    def test_rejecting_the_request_closes_its_task(self):
        request = self.raise_on(self.complete())
        task = self.approval_tasks(request)

        self.as_person(request, self.lab_head).action_reject("The worksheet confirms a dilution of 5.")

        self.assertEqual(request.status, "rejected")
        self.assertEqual((task.status, task.assignee_id), ("done", self.lab_head))
        self.assertFalse(self.approval_tasks(request))

    def test_a_signature_moves_the_task_to_the_role_of_the_next_level(self):
        role, manager = self.add_level()
        request = self.raise_on(self.complete())
        first = self.approval_tasks(request)

        self.sign(request)

        second = self.approval_tasks(request)
        self.assertEqual((first.status, first.assignee_id), ("done", self.lab_head))
        self.assertEqual((second.role_id, second.status), (role, "open"))
        self.assertTrue(self.as_person(second, manager).in_my_queue)

        self.as_person(request, manager).action_sign()

        self.assertEqual(request.status, "applied")
        self.assertEqual((second.status, second.assignee_id), ("done", manager))

    def test_a_next_level_of_the_same_role_gets_a_task_of_its_own(self):
        role = self.first_level().role_id
        self.add_level(role)
        request = self.raise_on(self.complete())
        first = self.approval_tasks(request)

        self.sign(request)

        second = self.approval_tasks(request)
        self.assertEqual(request.status, "requested")
        self.assertEqual(first.status, "done")
        self.assertNotEqual(second, first)
        self.assertEqual(second.role_id, role)

    def test_withdrawing_the_signature_brings_the_task_back_to_its_level(self):
        self.add_level()
        request = self.raise_on(self.complete())
        self.sign(request)
        second = self.approval_tasks(request)

        self.as_person(request, self.lab_head).action_withdraw()

        back = self.approval_tasks(request)
        self.assertEqual(second.status, "cancelled")
        self.assertEqual((back.role_id, back.status), (self.first_level().role_id, "open"))

    def test_a_correction_of_a_printed_result_gives_its_report_change_request_a_task_of_its_own(self):
        result = self.complete()
        self.sign()
        correction = self.raise_on(result)
        report_change = correction.report_change_request_id

        task = self.approval_tasks(report_change)
        self.assertEqual((task.role_id, task.status), (self.first_level(MODEL_TEST_REPORT).role_id, "open"))
        self.assertEqual(task.test_request_id, self.request)
        self.assertEqual(len(self.approval_tasks(correction)), 1)

        self.sign(report_change)

        # Approved, the report change waits for the corrected result without a task.
        self.assertEqual((report_change.status, task.status), ("approved", "done"))
        self.assertFalse(self.approval_tasks(report_change))

    def test_a_request_never_has_two_open_approval_tasks(self):
        request = self.raise_on(self.complete())
        task = self.approval_tasks(request)

        request.sudo()._open_approval_task()

        self.assertEqual(self.approval_tasks(request), task)

    def test_the_upgrade_gives_each_waiting_request_its_task_once(self):
        result = self.complete()
        self.sign()
        rejected = self.raise_on(self.report(), person=self.courier)
        self.as_person(rejected, self.lab_head).action_reject("The registered name has not changed.")
        request = self.raise_on(result)
        self.approval_tasks(request).unlink()

        self.migrate()

        task = self.approval_tasks(request)
        self.assertEqual((len(task), task.role_id), (1, self.first_level().role_id))
        self.assertFalse(self.notices(task, QUEUED_EVENT))
        self.assertFalse(self.approval_tasks(rejected))
        self.migrate()
        self.assertEqual(self.approval_tasks(request), task)
