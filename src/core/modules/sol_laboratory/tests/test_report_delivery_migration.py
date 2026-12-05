from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK

END_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.92.0" / "end-migrate.py"
TO_DELIVER_EVENT = "sol_laboratory.event_test_report_to_deliver"


@tagged("post_install", "-at_install")
class TestReportDeliveryMigration(ReportCase):
    """Reports issued before Sales started deliveries: those not sent wait for Sales, those sent count as started."""

    def issued(self, method="in_person"):
        self.request.write({"delivery_method": method, "delivery_note": "12 Nguyen Hue, Ho Chi Minh City"})
        self.complete()
        self.sign()
        return self.report()

    def before_upgrade(self, report):
        """Before the upgrade no delivery was started and no report had a delivery task."""
        self.env.cr.execute(
            "DELETE FROM medilab_task WHERE document_model = %s AND document_id = %s", [report._name, report.id]
        )
        self.env.cr.execute(
            "UPDATE medilab_test_report SET delivery_started_at = NULL, delivery_started_by_id = NULL WHERE id = %s",
            [report.id],
        )
        self.env.invalidate_all()

    def upgrade(self):
        load_script(str(END_MIGRATE), "end_migrate").migrate(self.env.cr, "20.0.1.91.0")
        self.env.invalidate_all()

    def notices(self, report):
        return self.env["mail.message"].search_count(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref(TO_DELIVER_EVENT).id),
            ]
        )

    def test_upgrade_gives_an_issued_report_not_sent_its_sales_task_without_a_new_notice(self):
        report = self.issued()
        notices = self.notices(report)
        self.before_upgrade(report)

        self.upgrade()

        self.assertEqual(len(self.report_tasks(report, "start_delivery")), 1)
        self.assertEqual(self.notices(report), notices)
        self.assertEqual(report.delivery_stage, "waiting")
        self.assertNotIn(report, self.waiting_for("to_deliver"))

    def test_a_delivery_recorded_before_the_upgrade_counts_as_started_and_returns_to_the_laboratory_when_revoked(self):
        report = self.issued()
        self.deliver_report(report)
        self.before_upgrade(report)

        self.upgrade()

        self.assertEqual(
            (report.delivery_started_at, report.delivery_started_by_id), (report.delivered_at, self.courier)
        )
        self.assertFalse(
            self.env[MODEL_TASK].search([("document_model", "=", report._name), ("document_id", "=", report.id)])
        )
        self.as_person(report, self.courier).action_revoke_delivery()
        self.assertEqual((report.status, report.delivery_stage), ("issued", "pickup"))
        self.assertIn(report, self.waiting_for("to_deliver"))

    def test_a_postal_delivery_recorded_before_the_upgrade_gets_a_posting_task_when_revoked(self):
        report = self.issued("post")
        self.deliver_report(report)
        self.before_upgrade(report)
        self.upgrade()

        self.as_person(report, self.courier).action_revoke_delivery()

        task = self.report_tasks(report, "post")
        self.assertEqual(len(task), 1)
        self.assertFalse(self.as_person(report, self.courier).can_record_delivery)
        self.as_person(task, self.courier).action_claim()
        self.env.invalidate_all()
        self.as_person(report, self.courier).action_record_delivery("Mai Thi Lan")
        self.assertEqual((report.status, task.status), ("delivered", "done"))
