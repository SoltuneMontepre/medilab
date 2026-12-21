from odoo.fields import Domain
from odoo.tests import tagged

from .scheduling_case import SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestTaskTestRequest(SchedulingCase):
    """The testers' tasks of one test request list together under it for the Lab Head and the head (SH-10)."""

    def test_a_testing_task_belongs_to_its_tests_request(self):
        task = self.testing_task(self.test)

        self.assertEqual(task.test_request_id, self.test.sample_id.request_id)

    def test_the_tasks_of_a_request_group_under_it(self):
        first = self.testing_task(self.test, assignee=self.tester)
        other = self.new_test()
        second = self.testing_task(other, assignee=self.other_tester)
        tasks = first | second

        groups = self.env[MODEL_TASK]._read_group([("id", "in", tasks.ids)], ["test_request_id"], ["__count"])

        self.assertEqual(
            sorted((request.id, count) for request, count in groups),
            sorted([(self.test.sample_id.request_id.id, 1), (other.sample_id.request_id.id, 1)]),
        )

    def test_a_task_on_no_request_has_none(self):
        task = self.env[MODEL_TASK].create(
            {
                "type_id": self.env.ref("sol_laboratory.task_type_general").id,
                "name": "Calibrate the balance",
                "assignee_id": self.tester.id,
                "deadline": "2030-01-01 00:00:00",
            }
        )

        self.assertFalse(task.test_request_id)

    def test_a_requests_summary_counts_its_done_tasks_whatever_the_filter(self):
        task = self.testing_task(self.test, assignee=self.tester)
        request = self.test.sample_id.request_id
        request.committed_date = "2030-01-15"
        before = self.env[MODEL_TASK].test_request_summary([request.id])[request.id]
        task.write({"status": "done"})

        summary = self.env[MODEL_TASK].test_request_summary([request.id])[request.id]

        self.assertEqual(summary["done"], before["done"] + 1)
        self.assertEqual(summary["total"], before["total"])
        self.assertEqual(summary["due"], "2030-01-15")
        self.assertTrue(summary["can_open"])

    def test_request_groups_come_newest_first_or_most_urgent_first(self):
        older, newer = self.test, self.new_test()
        tasks = self.testing_task(older) | self.testing_task(newer)
        older.sample_id.request_id.write({"request_date": "2030-01-01", "committed_date": "2030-01-05"})
        newer.sample_id.request_id.write({"request_date": "2030-01-03", "committed_date": "2030-01-20"})
        domain = Domain("id", "in", tasks.ids)

        def requests(option):
            groups = (
                self.env[MODEL_TASK]
                .with_context(request_group_order=option)
                .web_read_group(domain, ["test_request_id"], ["__count"])["groups"]
            )
            return [assert_instance(group["test_request_id"], tuple)[0] for group in assert_instance(groups, list)]

        newest, oldest = newer.sample_id.request_id.id, older.sample_id.request_id.id
        self.assertEqual(requests(None), [newest, oldest])
        self.assertEqual(requests("oldest"), [oldest, newest])
        self.assertEqual(requests("urgent"), [oldest, newest])

    def test_assigned_task_waits_for_its_assignee(self):
        self.testing_task(self.test, assignee=self.tester)
        request = self.test.sample_id.request_id

        summary = self.env[MODEL_TASK].with_user(self.tester.user_id).test_request_summary([request.id])
        waiting = summary[request.id]["waiting"]

        self.assertGreaterEqual(waiting, 1)

    def test_a_requests_tasks_list_together_by_its_newest_and_a_single_task_on_its_own(self):
        first = self.testing_task(self.test)
        other = self.testing_task(self.new_test())
        request = self.test.sample_id.request_id
        second = first.copy({"document_model": request._name, "document_id": request.id})
        domain = Domain("id", "in", (first | other | second).ids)

        def listed(option, order=None):
            tasks = self.env[MODEL_TASK].with_context(request_group_order=option)
            rows = tasks.web_search_read(domain, {"id": {}}, order=order)["records"]
            return [row["id"] for row in assert_instance(rows, list)]

        self.assertEqual(second.test_request_id, request)
        self.assertEqual(listed("recent"), [second.id, first.id, other.id])
        self.assertEqual(listed("oldest"), [first.id, second.id, other.id])
        self.assertEqual(listed("recent", order="id desc"), [second.id, other.id, first.id])
