from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .task_case import TaskCase
from odoo.addons.sol_laboratory.models.tasks.task_workspace import _split_task_title
from odoo.addons.sol_laboratory.services.record_id import persisted_id


@tagged("post_install", "-at_install")
class TestTaskWorkspace(TaskCase):
    def test_splits_concatenated_titles_without_duplicating_category_or_document_code(self):
        title, show_cat = _split_task_title("PTN.26.12.0025: Profenofos", "Sample test", "PTN.26.12.0025", "")
        self.assertEqual((title, show_cat), ("Profenofos", True))

        title2, show_cat2 = _split_task_title(
            "Sample retention: PTN.2026.0037", "Sample retention", "PTN.2026.0037", "PTN.2026.0037"
        )
        self.assertEqual((title2, show_cat2), ("Sample retention", False))

        title3, show_cat3 = _split_task_title("Calibrate analytical balance", "General task", "", "")
        self.assertEqual((title3, show_cat3), ("Calibrate analytical balance", True))

        title4, show_cat4 = _split_task_title("Báo giá đơn hàng: S00117", "Order quotation", "S00117", "S00117")
        self.assertEqual((title4, show_cat4), ("Báo giá đơn hàng", True))

    def test_computed_display_reference_and_urgency_fields_work_for_readable_tasks(self):
        overdue = self.create_by_hand(
            self.chemist, name="Check reagents", deadline=fields.Datetime.now() - timedelta(hours=3)
        )
        queued = self.receive_sample(self.chemistry)

        chemist_tasks = self.as_person(self.tasks, self.chemist)
        expected_code = f"TSK-{persisted_id(overdue):04d}"
        self.assertEqual(chemist_tasks.browse(overdue.ids).task_code, expected_code)
        self.assertIn(overdue, chemist_tasks.search([("task_code", "ilike", expected_code)]))
        self.assertIn(overdue, chemist_tasks.search([("task_code", "ilike", f"#{persisted_id(overdue)}")]))
        self.assertEqual(chemist_tasks.browse(overdue.ids).display_title, "Check reagents")
        self.assertEqual(chemist_tasks.browse(overdue.ids).display_category, "General task")
        self.assertFalse(chemist_tasks.browse(overdue.ids).has_document)
        self.assertTrue(chemist_tasks.browse(overdue.ids).is_overdue)
        self.assertIn(overdue, chemist_tasks.search([("is_overdue", "=", True)]))

        queued_read = chemist_tasks.browse(queued.ids)
        self.assertTrue(queued_read.has_document)
        self.assertTrue(queued_read.document_ref_code)
        self.assertTrue(queued_read.document_ref_icon)
        self.assertIn(queued, chemist_tasks.search([("has_document", "=", True)]))

    def test_drawer_loads_details_posts_comment_and_enforces_access(self):
        task = self.create_by_hand(self.chemist, name="Prepare buffer", note="Use volumetric flask")
        other = self.create_by_hand(self.microbiologist, name="Private task")

        chemist_tasks = self.as_person(self.tasks, self.chemist)
        detail = chemist_tasks.get_task_drawer_data(persisted_id(task))
        self.assertEqual(detail["title"], "Prepare buffer")
        self.assertEqual(detail["note"], "Use volumetric flask")

        after_comment = chemist_tasks.post_drawer_comment(persisted_id(task), "Buffer prepared and labeled.")
        bodies = [act["body"] for act in after_comment["activities"]]
        self.assertIn("Buffer prepared and labeled.", bodies)

        with self.assertRaises(AccessError):
            chemist_tasks.get_task_drawer_data(persisted_id(other))

        with self.assertRaises(UserError):
            chemist_tasks.post_drawer_comment(persisted_id(task), "   ")
