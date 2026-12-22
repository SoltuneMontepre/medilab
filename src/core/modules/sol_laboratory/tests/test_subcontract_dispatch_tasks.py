from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_METHOD,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_ROLE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TASK_ASSIGNED
from odoo.addons.sol_laboratory.services.model_lookup import record_as


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestSubcontractDispatchTasks(DispatchCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.courier.user_id.notification_type = "inbox"
        cls.dispatch_task_type = record_as(
            cls.env.ref("sol_laboratory.task_type_subcontract_dispatch"), cls.env[MODEL_TASK_TYPE]
        )
        cls.dispatch_task_type.write({"route": "role", "role_id": cls.delivery_role.id})

    def dispatch_tasks(self, dispatch):
        return (
            self.env[MODEL_TASK]
            .sudo()
            .search([("document_model", "=", MODEL_SUBCONTRACT_DISPATCH), ("document_id", "=", dispatch.id)])
        )

    def test_draft_dispatch_queues_task_and_notifies_sample_delivery_staff(self):
        dispatch = self.outsource()
        tasks = self.dispatch_tasks(dispatch)

        self.assertEqual(len(tasks), 1)
        task = tasks
        self.assertEqual(task.status, "open")
        self.assertFalse(task.assignee_id)
        self.assertTrue(self.as_person(task, self.courier).in_my_queue)

        notices = (
            self.env[MODEL_MAIL_MESSAGE]
            .sudo()
            .search(
                [
                    ("model", "=", MODEL_TASK),
                    ("res_id", "=", task.id),
                    ("notification_ids.res_partner_id", "=", self.courier.user_id.partner_id.id),
                ]
            )
        )
        self.assertEqual(len(notices), 1)

    def test_assigning_courier_assigns_task_and_notifies_courier(self):
        dispatch = self.outsource()
        task = self.dispatch_tasks(dispatch)

        self.as_person(dispatch, self.head).write({"courier_id": self.courier.id})

        self.assertEqual(task.status, "assigned")
        self.assertEqual(task.assignee_id, self.courier)
        self.assertTrue(self.as_person(task, self.courier).is_mine)
        assigned = (
            self.env[MODEL_MAIL_MESSAGE]
            .sudo()
            .search(
                [
                    ("model", "=", MODEL_TASK),
                    ("res_id", "=", task.id),
                    ("subtype_id.code", "=", EVENT_TASK_ASSIGNED),
                    ("notification_ids.res_partner_id", "=", self.courier.user_id.partner_id.id),
                ]
            )
        )
        self.assertEqual(len(assigned), 1)

        # Clearing the courier on a draft dispatch returns the task to the queue.
        self.as_person(dispatch, self.head).write({"courier_id": False})
        self.assertEqual(task.status, "open")
        self.assertFalse(task.assignee_id)

    def test_claiming_dispatch_task_sets_courier_and_opens_dispatch(self):
        dispatch = self.outsource()
        task = self.dispatch_tasks(dispatch)

        action = self.as_person(task, self.courier).action_claim()

        self.assertEqual(dispatch.courier_id, self.courier)
        self.assertTrue(self.as_person(dispatch, self.courier).can_hand_over)
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["next"]["res_model"], "medilab.task")

    def test_sending_dispatch_closes_task_and_cancelling_cancels_it(self):
        dispatch = self.outsource()
        task = self.dispatch_tasks(dispatch)

        self.send_dispatch(dispatch)
        self.assertEqual(task.status, "done")

        second = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.head).create(
            {"subcontractor_id": self.southern.id}
        )
        second_task = self.dispatch_tasks(second)
        self.assertEqual(second_task.status, "open")
        self.as_person(second, self.head).action_cancel()
        self.assertEqual(second_task.status, "cancelled")

    def test_new_dispatch_button_creates_draft_dispatch_for_unassigned_outsourced_test(self):
        dispatch = self.outsource()
        with self.assertRaises(UserError):
            self.as_person(self.test, self.head).action_new_dispatch()

        self.as_person(dispatch, self.head).action_cancel()
        action = self.as_person(self.test, self.head).action_new_dispatch()

        self.assertEqual(action["res_model"], MODEL_SUBCONTRACT_DISPATCH)
        created = self.env[MODEL_SUBCONTRACT_DISPATCH].browse(action["res_id"])
        self.assertEqual(created.status, "draft")
        self.assertEqual(created.subcontractor_id, self.northern)
        self.assertIn(self.test, created.sample_test_ids)

    def test_way_of_testing_list_view_shows_parameter_method_and_subcontractor(self):
        view = self.env[MODEL_PARAMETER_METHOD].get_view(view_type="list")
        arch = view["arch"]
        self.assertIn('name="parameter_id"', arch)
        self.assertIn('name="method_id"', arch)
        self.assertIn('name="subcontractor_id"', arch)

    def test_tasks_menu_includes_subcontract_dispatches(self):
        tasks_root = self.env.ref("sol_laboratory.menu_tasks_root")
        action = self.env.ref("sol_laboratory.action_medilab_subcontract_dispatch")
        children = self.env["ir.ui.menu"].sudo().search([("parent_id", "=", tasks_root.id)])
        self.assertIn(action, children.mapped("action"))

    def test_department_and_person_routes_create_and_sync_carry_tasks(self):
        self.dispatch_task_type.write({"route": "department"})
        dept_dispatch = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.head).create(
            {"subcontractor_id": self.southern.id}
        )
        dept_task = self.dispatch_tasks(dept_dispatch)
        self.assertEqual(dept_task.status, "open")
        self.assertEqual(dept_task.department_id, self.head.department_id)

        self.dispatch_task_type.write({"route": "person"})
        person_dispatch = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.head).create(
            {"subcontractor_id": self.coastal.id}
        )
        person_task = self.dispatch_tasks(person_dispatch)
        self.assertEqual(person_task.status, "assigned")
        self.assertEqual(person_task.assignee_id, self.head)

        self.as_person(person_dispatch, self.head).write({"courier_id": self.courier.id})
        self.assertEqual(person_task.assignee_id, self.courier)
        self.as_person(person_dispatch, self.head).write({"courier_id": False})
        self.assertEqual(person_task.status, "assigned")
        self.assertEqual(person_task.assignee_id, self.head)

    def test_backfill_and_courier_change_handle_existing_draft_without_task(self):
        dispatch = self.outsource()
        self.dispatch_tasks(dispatch).sudo().unlink()
        self.assertFalse(self.dispatch_tasks(dispatch))

        self.as_person(dispatch, self.head).write({"courier_id": self.courier.id})

        tasks = self.dispatch_tasks(dispatch)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks.status, "assigned")
        self.assertEqual(tasks.assignee_id, self.courier)
        self.assertEqual(dispatch._open_carry_task(), tasks)

    def test_naming_the_delivery_role_routes_the_carry_task_type(self):
        administrators = self.env.ref("sol_laboratory.role_administrator")
        self.dispatch_task_type.write({"role_id": administrators.id})
        reception_task_type = self.env.ref("sol_laboratory.task_type_sample_reception")
        reception_task_type.write({"route": "role", "role_id": administrators.id})
        carriers = self.env[MODEL_ROLE].create({"code": "carriers", "name": "Carriers"})

        self.env[MODEL_RES_CONFIG_SETTINGS].create({"sample_delivery_role_id": carriers.id}).execute()
        self.assertEqual(self.dispatch_task_type.role_id, carriers)
        self.assertEqual(reception_task_type.role_id, carriers)

        self.env[MODEL_RES_CONFIG_SETTINGS].create({"sample_delivery_role_id": self.delivery_role.id}).execute()
        self.assertEqual(self.dispatch_task_type.role_id, self.delivery_role)
        self.assertEqual(reception_task_type.role_id, self.delivery_role)

        others = self.env[MODEL_ROLE].create({"code": "others", "name": "Others"})
        self.dispatch_task_type.write({"role_id": others.id})
        self.env[MODEL_RES_CONFIG_SETTINGS].create({"sample_delivery_role_id": carriers.id}).execute()
        self.assertEqual(self.dispatch_task_type.role_id, others)

    def test_cancelling_the_request_cancels_the_draft_dispatch_it_empties_and_its_task(self):
        dispatch = self.outsource()
        task = self.dispatch_tasks(dispatch)

        self.request.sudo().action_cancel()

        self.assertFalse(dispatch.sample_test_ids)
        self.assertEqual((dispatch.status, task.status), ("cancelled", "cancelled"))
