from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestDemoTaskLanguage(TransactionCase):
    """A Vietnamese reader finds the demo's tasks in queues and under names in Vietnamese (SH-08)."""

    def test_each_department_has_one_queue_named_in_vietnamese(self):
        tasks = self.env[MODEL_TASK].with_context(lang=VIETNAMESE)
        for department in (
            self.env.ref("sol_demo.demo_hr_department_chemistry"),
            self.env.ref("sol_demo.demo_hr_department_microbiology"),
        ):
            with self.subTest(department=department.name):
                groups = tasks._read_group([("department_id", "=", department.id)], ["queue_name"])

                self.assertEqual([name for (name,) in groups], [department.with_context(lang=VIETNAMESE).name])

    def test_a_role_queue_is_named_in_vietnamese(self):
        task = self.env.ref("sol_demo.demo_task_sample_collection_planned").with_context(lang=VIETNAMESE)

        self.assertEqual(task.queue_name, task.role_id.name)
        self.assertNotEqual(task.queue_name, task.with_context(lang="en_US").queue_name)

    def test_the_tasks_written_by_hand_are_named_in_vietnamese(self):
        names = (
            (self.env.ref("sol_demo.demo_task_standard_solutions"), "Pha dung dịch chuẩn chì"),
            (self.env.ref("sol_demo.demo_task_ph_meter_log"), "Kiểm tra nhật ký hiệu chuẩn máy đo pH"),
            (
                self.env.ref("sol_demo.demo_task_sample_collection_planned"),
                "Lấy mẫu nước ao tại trang trại của Phạm Văn Long",
            ),
            (self.env.ref("sol_demo.demo_task_sample_test_coliforms"), "Coliform trên mẫu nước sạch"),
        )
        for task, name in names:
            with self.subTest(task=name):
                self.assertEqual(task.with_context(lang=VIETNAMESE).name, name)

    def test_a_task_note_written_by_hand_reads_in_vietnamese(self):
        task = self.env.ref("sol_demo.demo_task_internal_audit").with_context(lang=VIETNAMESE)

        self.assertEqual(task.note, "Mang theo hồ sơ sự không phù hợp của quý trước.")
