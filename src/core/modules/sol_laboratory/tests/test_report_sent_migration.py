from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import tagged

from .report_case import ReportCase

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.88.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestReportSentMigration(ReportCase):
    """Reports whose delivery was recorded before reports had a sent state stayed issued, and their requests reported."""

    def migrate(self):
        self.env.flush_all()
        load_script(str(POST_MIGRATE), "report_sent_post").migrate(self.env.cr, "20.0.1.87.0")
        self.env.invalidate_all()

    def issued(self):
        self.complete()
        self.sign()
        return self.report()

    def test_a_delivered_report_and_its_request_are_sent_to_the_customer(self):
        report = self.issued()
        # Before the upgrade, recording the delivery left the report issued.
        report.sudo().write({"delivered_at": "2026-11-20 03:00:00", "delivered_by_id": self.courier.id})

        self.migrate()

        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        self.migrate()
        self.assertEqual((report.status, self.request.status), ("delivered", "delivered"))

    def test_a_report_not_delivered_stays_issued_to_deliver(self):
        report = self.issued()

        self.migrate()

        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertIn(report, self.waiting_for("to_deliver"))

    def test_a_replaced_report_stays_replaced_and_its_request_waits_for_the_replacement(self):
        report = self.issued()
        report.sudo().write({"delivered_at": "2026-11-20 03:00:00", "status": "replaced"})

        self.migrate()

        self.assertEqual((report.status, self.request.status), ("replaced", "reported"))
