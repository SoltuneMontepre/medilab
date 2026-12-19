from collections import Counter

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import TESTING_ACTION


@tagged("post_install", "-at_install")
class TestDemoTestingTasks(TransactionCase):
    """Each demo sample test waits in its department's queue as one testing task, so one tester claims it."""

    def test_no_sample_test_has_two_open_testing_tasks(self):
        tasks = self.env[MODEL_TASK]
        open_tasks = tasks.search(tasks._system_tasks_domain(MODEL_SAMPLE_TEST, TESTING_ACTION))
        counts = Counter(open_tasks.mapped("document_id"))
        tests = self.env[MODEL_SAMPLE_TEST].browse([test_id for test_id, count in counts.items() if count > 1])

        self.assertFalse(tests.mapped(lambda test: f"{test.sample_id.code}: {test.display_name}"))

    def test_the_demo_testing_tasks_name_their_parameter_in_each_language(self):
        tasks = (
            self.env.ref("sol_demo.demo_task_sample_test_lead_urgent")
            | self.env.ref("sol_demo.demo_task_sample_test_label_scan_lead")
            | self.env.ref("sol_demo.demo_sample_test_reception_lead")._testing_task()
        )
        for task in tasks:
            code = self.env[MODEL_SAMPLE_TEST].browse(task.document_id).sample_id.code
            with self.subTest(sample=code):
                self.assertEqual(task.with_context(lang="vi_VN").name, f"{code}: Chì (Pb)")
                self.assertEqual(task.with_context(lang="en_US").name, f"{code}: Lead (Pb)")

    def test_the_domestic_water_lead_test_has_the_task_its_department_scan_queued(self):
        test = self.env.ref("sol_demo.demo_sample_test_reception_lead")

        self.assertEqual(test._testing_task().name, f"{test.sample_id.code}: {test.parameter_id.display_name}")
