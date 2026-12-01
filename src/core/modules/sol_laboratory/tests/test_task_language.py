from datetime import timedelta

from odoo.tests import tagged

from .task_case import TaskCase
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
