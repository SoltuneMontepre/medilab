from pathlib import Path

from freezegun import freeze_time

from odoo.modules.module import load_script
from odoo.tests import tagged

from .plan_proposals import PlanProposesOnly
from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_RECEIVED_TRIGGER, TESTING_ACTION

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.79.0" / "post-migrate.py"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestDuplicateTestingTaskMigration(PlanProposesOnly, SchedulingCase):
    """Before a sample test was kept to one open testing task, demo data gave the lead test a second one, and two
    testers claimed one each."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.task = cls.testing_task(cls.test, cls.tester)
        cls.second = cls.duplicate(cls.other_tester)
        cls.single_test = cls.new_test()
        cls.single_task = cls.testing_task(cls.single_test, cls.tester)

    @classmethod
    def duplicate(cls, assignee, status="assigned"):
        """A second testing task of the lead test, opened before the rule refused one."""
        task = cls.env[MODEL_TASK]._create_for_event(
            SAMPLE_RECEIVED_TRIGGER, document=cls.test, department=cls.department, status="done"
        )
        cls.env.cr.execute(
            "UPDATE medilab_task SET status = %s, assignee_id = %s WHERE id = %s", [status, assignee.id, task.id]
        )
        cls.env.invalidate_all()
        return task

    def migrate(self):
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.78.0")
        self.env.invalidate_all()

    def open_tasks(self, test):
        return self.env[MODEL_TASK]._system_tasks_of(test, TESTING_ACTION)

    def test_the_older_of_two_claimed_tasks_stays_and_the_other_is_cancelled(self):
        self.migrate()

        self.assertEqual((self.task.status, self.second.status), ("assigned", "cancelled"))
        self.assertEqual(self.open_tasks(self.test), self.task)
        self.assertEqual(self.test.status, "assigned")
        self.assertFalse(self.test.with_user(self.other_tester.user_id).is_mine)

    def test_a_started_task_stays_rather_than_an_older_claimed_one(self):
        self.env.cr.execute("UPDATE medilab_task SET status = 'in_progress' WHERE id = %s", [self.second.id])
        self.env.invalidate_all()

        self.migrate()

        self.assertEqual((self.task.status, self.second.status), ("cancelled", "in_progress"))

    def test_the_task_holding_the_scheduled_booking_stays(self):
        bookings = self.schedule(self.test, self.tester)
        self.env.cr.execute(
            "UPDATE medilab_machine_booking SET task_id = %s WHERE id IN %s", [self.second.id, tuple(bookings.ids)]
        )
        self.env.invalidate_all()

        self.migrate()

        self.assertEqual((self.task.status, self.second.status), ("cancelled", "assigned"))

    def test_a_test_with_one_open_testing_task_keeps_it(self):
        self.migrate()

        self.assertEqual((self.single_task.status, self.single_task.assignee_id), ("assigned", self.tester))
        self.assertEqual(self.single_test.status, "assigned")
