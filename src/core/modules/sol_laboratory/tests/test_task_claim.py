from odoo.tests import tagged

from .task_case import TaskCase


@tagged("post_install", "-at_install")
class TestTaskClaim(TaskCase):
    def test_claiming_a_task_opens_my_tasks_with_it_on_top(self):
        earlier = self.create_by_hand(self.chemist)
        queued = self.receive_sample(self.chemistry)

        notice = self.as_person(queued, self.chemist).action_claim()

        action = notice["params"]["next"]
        self.assertEqual(action["res_model"], "medilab.task")
        self.assertEqual(action["path"], "my-tasks")
        mine = self.env["medilab.task"].with_user(self.chemist.user_id).with_context(**action["context"])
        rows = mine.web_search_read([("id", "in", (earlier | queued).ids)], {"id": {}})["records"]
        self.assertEqual([row["id"] for row in rows][0], queued.id)

    def test_a_list_sorted_by_the_person_keeps_their_order(self):
        earlier = self.create_by_hand(self.chemist)
        queued = self.receive_sample(self.chemistry)
        self.as_person(queued, self.chemist).action_claim()

        mine = self.env["medilab.task"].with_context(medilab_claimed_task_ids=queued.ids)
        rows = mine.web_search_read([("id", "in", (earlier | queued).ids)], {"id": {}}, order="id")["records"]

        self.assertEqual([row["id"] for row in rows], sorted((earlier | queued).ids))
