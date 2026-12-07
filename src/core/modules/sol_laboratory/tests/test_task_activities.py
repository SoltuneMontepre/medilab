from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PERSON,
    MODEL_RES_USERS,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestTaskActivities(TransactionCase):
    """The activities menu of the top bar counts the person's open tasks: late, due today and later."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.person = cls.env[MODEL_PERSON].create({"name": "Tran Thi Mai", "login": "task.activities.person"})
        cls.department = cls.env[MODEL_DEPARTMENT].create({"name": "Task activities"})
        cls.task_type = cls.env[MODEL_TASK_TYPE].search([], limit=1)

    def task(self, deadline, status="assigned", person=None):
        return self.env[MODEL_TASK].create(
            {
                "type_id": self.task_type.id,
                "name": "Task activity",
                "department_id": self.department.id,
                "assignee_id": (person or self.person).id,
                "status": status,
                "deadline": deadline,
            }
        )

    def group(self):
        groups = self.env[MODEL_RES_USERS].with_user(self.person.user_id)._get_activity_groups()
        return next((group for group in groups if group.get("is_medilab_task")), None)

    def test_a_person_without_open_tasks_has_no_tasks_group(self):
        self.task(fields.Datetime.now(), status="done")
        self.assertIsNone(self.group())

    def test_open_tasks_count_as_late_today_and_later(self):
        day_start, _day_end = self.env[MODEL_TASK].with_user(self.person.user_id)._today_bounds()
        self.task(day_start - timedelta(hours=2))
        self.task(day_start + timedelta(hours=1), status="in_progress")
        self.task(day_start + timedelta(days=3))
        self.task(False)
        self.task(day_start - timedelta(days=1), status="cancelled")
        other = self.env[MODEL_PERSON].create({"name": "Le Van Nam", "login": "task.activities.other"})
        self.task(day_start - timedelta(days=1), person=other)

        group = assert_instance(self.group(), dict)

        self.assertEqual(
            (group["overdue_count"], group["today_count"], group["planned_count"], group["total_count"]), (1, 1, 2, 2)
        )
        self.assertEqual(group["model"], MODEL_TASK)
