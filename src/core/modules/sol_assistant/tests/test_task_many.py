from datetime import datetime, timedelta

from odoo import fields
from odoo.tests import tagged

from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.operations.task_many import (
    all_mine,
    cancel_many,
    reschedule_many,
    start_many,
    started_many,
    status_lines,
)
from odoo.addons.sol_assistant.operations.tasks import list_tasks
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TASK_TYPE
from odoo.addons.sol_laboratory.constants.tasks import MANUAL_TRIGGER
from odoo.addons.sol_laboratory.tests.scheduling_case import SchedulingCase


@tagged("post_install", "-at_install")
class TaskManyTest(SchedulingCase):
    """Changes to several tasks at once, each made on its own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        task_type = cls.env[MODEL_TASK_TYPE].create(
            {"code": "bench_chore", "name": "Bench chore", "trigger": MANUAL_TRIGGER, "route": "department"}
        )

        def task(name, person, status="assigned", deadline=datetime(2027, 1, 4, 9, 0)):
            return cls.env[MODEL_TASK].create(
                {
                    "type_id": task_type.id,
                    "name": name,
                    "department_id": cls.department.id,
                    "assignee_id": person.id,
                    "status": status,
                    "deadline": deadline,
                }
            )

        cls.mine = task("Calibrate the balance", cls.tester) | task("Clean the hood", cls.tester)
        cls.started = task("Check the fridge", cls.tester, "in_progress")
        cls.task = staticmethod(task)

    def env_of(self, person):
        return self.env(user=person.user_id)

    def test_a_task_that_is_refused_leaves_the_others_started(self):
        env = self.env_of(self.tester)
        arguments = {"task_ids": [*self.mine.ids, self.started.id]}
        data = start_many(env, arguments)
        self.assertEqual((data["done"], data["refused"]), (2, 1), data)
        self.assertEqual(self.mine.mapped("status"), ["in_progress", "in_progress"])
        sentence = started_many(env, arguments, data)
        self.assertIn("were started", sentence)
        self.assertIn("Not started", sentence)

    def test_the_card_lists_each_task_with_its_new_status(self):
        summary = status_lines(self.env_of(self.tester), {"task_ids": self.mine.ids}, "in_progress")
        self.assertEqual(len(summary["lines"]), 2)
        self.assertTrue(all(line["changes"] for line in summary["lines"]))

    def test_changing_someone_elses_task_asks_first(self):
        env = self.env_of(self.tester)
        self.assertEqual(all_mine(env, {"task_ids": self.mine.ids}), TIER_WRITE)
        # Whose a task is depends on who reads it, which the cache of one test does not tell apart.
        self.env.invalidate_all()
        self.assertEqual(all_mine(self.env_of(self.head), {"task_ids": self.mine.ids}), TIER_CONFIRM)

    def test_several_tasks_get_one_deadline_and_cancel_together(self):
        env = self.env
        data = reschedule_many(env, {"task_ids": self.mine.ids, "deadline": "2027-01-05 10:00"})
        self.assertEqual(data["done"], 2, data)
        self.assertEqual(len(set(self.mine.mapped("deadline"))), 1)
        self.assertNotEqual(self.mine[0].deadline, datetime(2027, 1, 4, 9, 0))
        self.assertEqual(cancel_many(env, {"task_ids": self.mine.ids})["done"], 2)
        self.assertEqual(self.mine.mapped("status"), ["cancelled", "cancelled"])

    def test_urgent_tasks_are_those_overdue_or_due_by_tomorrow_nearest_first(self):
        now = fields.Datetime.now()
        self.task("Due tomorrow", self.tester, deadline=now + timedelta(days=1))
        self.task("Overdue", self.tester, deadline=now - timedelta(days=2))
        self.task("Due next week", self.tester, deadline=now + timedelta(days=6))
        listed = list_tasks(self.env_of(self.tester), {"list": "open", "due": "urgent"})
        self.assertEqual([row["name"] for row in listed["tasks"]], ["Overdue", "Due tomorrow"])
