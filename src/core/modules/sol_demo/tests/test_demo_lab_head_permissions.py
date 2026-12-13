from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDemoLabHeadPermissions(TransactionCase):
    def test_the_lab_head_holds_every_head_of_department_permission_on_every_department(self):
        head = self.env.ref("sol_demo.demo_role_head_of_department").permission_ids
        lab_head = self.env.ref("sol_demo.demo_role_lab_head").permission_ids
        held = {
            (permission.document_model, permission.action)
            for permission in lab_head
            if permission.scope in {"all", "any_department"}
        }

        missing = [permission.code for permission in head if (permission.document_model, permission.action) not in held]

        self.assertFalse(missing, f"The lab head lacks, on every department: {missing}")
        lab_head_user = self.env.ref("sol_demo.demo_res_users_lab_head")
        self.assertTrue(lab_head_user.has_group("sol_laboratory.group_permission_task_read_any_department"))
        self.assertTrue(lab_head_user.has_group("sol_laboratory.group_permission_task_edit_any_department"))
        self.assertFalse(lab_head_user.has_group("sol_laboratory.group_permission_task_read_all"))

    def test_the_lab_head_does_not_see_commercial_role_tasks(self):
        lab_head_user = self.env.ref("sol_demo.demo_res_users_lab_head")
        sales_role = self.env.ref("sol_demo.demo_role_sales")
        visible_tasks = self.env["medilab.task"].with_user(lab_head_user).search([])
        sales_role_tasks = visible_tasks.sudo().filtered(
            lambda task: (
                not task.department_id
                and task.type_id.route == "role"
                and task.type_id.role_id == sales_role
                and task.assignee_id.user_id != lab_head_user
            )
        )
        self.assertFalse(sales_role_tasks)
