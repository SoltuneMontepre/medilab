from datetime import timedelta

from odoo.tests import tagged

from .task_case import SIGNATURE_REQUESTED, TaskCase
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_LANG

ENGLISH = "en_US"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestTaskLanguage(TaskCase):
    """Each person reads a task the system names in their own language, whoever's action created it (SH-08)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env[MODEL_RES_LANG]._activate_lang(VIETNAMESE)
        cls.testing.update_field_translations("name", {VIETNAMESE: "Kiểm nghiệm chỉ tiêu"})

    def test_a_task_the_system_creates_is_named_in_each_language(self):
        task = self.receive_sample(self.chemistry).with_context(lang=VIETNAMESE)

        self.assertEqual(task.name, f"Kiểm nghiệm chỉ tiêu: {self.chemistry.display_name}")
        self.assertEqual(task.with_context(lang=ENGLISH).name, f"Testing a parameter: {self.chemistry.display_name}")

    def test_queues_are_named_and_grouped_in_each_readers_language(self):
        self.env.company.partner_id.lang = ENGLISH
        self.chemistry.update_field_translations("name", {VIETNAMESE: "Hóa học"})
        self.signer_role.update_field_translations("name", {VIETNAMESE: "Người ký"})
        tasks = self.receive_sample(self.chemistry) | self.tasks._create_for_event(SIGNATURE_REQUESTED)
        english = self.chemistry.with_context(lang=ENGLISH).name

        self.assertEqual(tasks.with_context(lang=VIETNAMESE).mapped("queue_name"), ["Hóa học", "Người ký"])
        self.assertEqual(tasks.with_context(lang=ENGLISH).mapped("queue_name"), [english, "Signer"])
        groups = self.tasks.with_context(lang=VIETNAMESE)._read_group([("id", "in", tasks.ids)], ["queue_name"])
        self.assertEqual(sorted(name for (name,) in groups), ["Hóa học", "Người ký"])

    def test_a_queue_translated_after_its_tasks_groups_them_under_one_name(self):
        self.env.company.partner_id.lang = ENGLISH
        before = self.receive_sample(self.chemistry)
        self.chemistry.update_field_translations("name", {VIETNAMESE: "Hóa học"})
        after = self.receive_sample(self.chemistry)
        tasks = before | after

        self.assertEqual(tasks.with_context(lang=VIETNAMESE).mapped("queue_name"), ["Hóa học", "Hóa học"])
        groups = self.tasks.with_context(lang=VIETNAMESE)._read_group([("id", "in", tasks.ids)], ["queue_name"])
        self.assertEqual([name for (name,) in groups], ["Hóa học"])

    def test_loading_a_modules_terms_renames_the_queues(self):
        task = self.receive_sample(self.chemistry)
        self.env.cr.execute(
            "UPDATE medilab_task SET queue_name = jsonb_set(queue_name, '{vi_VN}', '\"Stale\"') WHERE id = %s",
            [task.id],
        )
        task.invalidate_recordset(["queue_name"])

        self.env["ir.module.module"]._load_module_terms(["sol_laboratory"], [VIETNAMESE])

        self.assertEqual(
            task.with_context(lang=VIETNAMESE).queue_name, self.chemistry.with_context(lang=VIETNAMESE).name
        )

    def test_a_name_a_person_edits_reads_the_same_in_every_language(self):
        task = self.receive_sample(self.chemistry)

        task.with_context(lang=VIETNAMESE).name = "Đo chì mẫu PTN-0042"

        self.assertEqual(task.with_context(lang=ENGLISH).name, "Đo chì mẫu PTN-0042")

    def test_the_calendar_event_is_titled_in_each_language(self):
        self.chemist.user_id.lang = VIETNAMESE
        task = self.receive_sample(self.chemistry).with_context(lang=ENGLISH)

        task.write(
            {
                "assignee_id": self.chemist.id,
                "status": "assigned",
                "planned_start": self.tomorrow,
                "planned_end": self.tomorrow + timedelta(hours=2),
            }
        )

        event = self.env["calendar.event"].sudo().search([("medilab_task_id", "=", task.id)])
        self.assertEqual(
            event.with_context(lang=VIETNAMESE).name, f"Kiểm nghiệm chỉ tiêu: {self.chemistry.display_name}"
        )
        self.assertEqual(event.with_context(lang=ENGLISH).name, f"Testing a parameter: {self.chemistry.display_name}")
