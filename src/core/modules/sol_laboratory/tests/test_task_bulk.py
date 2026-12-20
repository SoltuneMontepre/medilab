from odoo.tests import tagged

from .task_case import TaskCase


@tagged("post_install", "-at_install")
class TestTaskBulk(TaskCase):
    """The list's actions on a selection act on the tasks they suit and skip the others with their reason (SH-10)."""

    def test_claiming_a_selection_claims_the_queued_tasks_and_skips_an_assigned_one(self):
        queued = self.receive_sample(self.chemistry)
        assigned = self.create_by_hand(self.chemist)

        notice = self.as_person(queued | assigned, self.chemist).action_claim_selected()

        self.assertEqual(queued.status, "assigned")
        self.assertEqual(queued.assignee_id, self.chemist)
        self.assertEqual(notice["params"]["type"], "warning")
        self.assertIn(assigned.name, notice["params"]["message"])
        self.assertEqual(notice["params"]["next"]["tag"], "soft_reload")

    def test_marking_a_selection_done_skips_a_task_the_system_closes(self):
        system = self.receive_sample(self.chemistry)
        self.as_person(system, self.chemist).action_claim()
        by_hand = self.create_by_hand(self.chemist)

        self.as_person(system | by_hand, self.chemist).action_done_selected()

        self.assertEqual(by_hand.status, "done")
        self.assertEqual(system.status, "assigned")

    def test_a_selection_no_task_suits_changes_nothing(self):
        assigned = self.create_by_hand(self.chemist)

        notice = self.as_person(assigned, self.chemist).action_claim_selected()

        self.assertEqual(assigned.status, "assigned")
        self.assertEqual(notice["params"]["type"], "danger")

    def test_every_suited_task_of_a_selection_is_done(self):
        first, second = self.create_by_hand(self.chemist), self.create_by_hand(self.chemist)

        notice = self.as_person(first | second, self.chemist).action_done_selected()

        self.assertEqual((first | second).mapped("status"), ["done", "done"])
        self.assertEqual(notice["params"]["type"], "success")
