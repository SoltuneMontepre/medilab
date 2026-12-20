from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

QUEUE_LIST = "sol_laboratory.view_medilab_task_queue_list"
ALL_TASKS_LIST = "sol_laboratory.view_medilab_task_list"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestDepartmentQueueReader(SchedulingCase):
    """A person of the department who holds no permission, such as a deputy head whose backup role has ended, reads the
    department's queue without any permission."""

    def test_a_person_without_permissions_reads_the_department_queue_lists(self):
        task = self.testing_task(self.test)
        deputy = self.create_person("Phan Thi Thu", self.department, "thu.deputy")
        tasks = self.env[MODEL_TASK].with_user(deputy.user_id)
        for xml_id in (QUEUE_LIST, ALL_TASKS_LIST):
            with self.subTest(view=xml_id):
                views = tasks.get_views([(self.env.ref(xml_id).id, "list")])
                specification = {name: {} for name in views["models"][MODEL_TASK]["fields"]}

                records = tasks.search([("id", "=", task.id)]).web_read(specification)

                self.assertEqual([record["id"] for record in records], task.ids)
                self.assertFalse(records[0]["can_book_result_machine"])
