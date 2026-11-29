from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestDemoLabHeadPermissions(TransactionCase):
    def test_the_lab_head_holds_every_head_of_department_permission_on_every_department(self):
        head = self.env.ref("sol_demo.demo_role_head_of_department").permission_ids
        lab_head = self.env.ref("sol_demo.demo_role_lab_head").permission_ids
        held = {(permission.document_model, permission.action) for permission in lab_head if permission.scope == "all"}

        missing = [permission.code for permission in head if (permission.document_model, permission.action) not in held]

        self.assertFalse(missing, f"The lab head lacks, on every department: {missing}")
        self.assertTrue(
            self.env.ref("sol_demo.demo_res_users_lab_head").has_group("sol_laboratory.group_permission_task_edit_all")
        )
