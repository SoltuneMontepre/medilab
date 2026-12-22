from odoo.tests import tagged

from .signing_case import SigningCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TASK, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.tasks import SIGNING_ACTION

SIGNING_JOB = "sol_laboratory.scheduled_job_digital_signing_sign"
SIGNING_TYPE = "sol_laboratory.task_type_report_signing"


@tagged("post_install", "-at_install")
class TestReportPendingSigningTask(SigningCase):
    """The lab head's signing task of a report stays open while the report waits for its digital signature, and is done
    once the report is issued."""

    def open_signing_task(self, report):
        return self.env[MODEL_TASK]._system_tasks_of(report, SIGNING_ACTION)

    def pending_report(self):
        """The report of the lead request, signed by the lab head while VNPT SmartCA is down."""
        self.smartca.down = True
        report = self.issue()
        self.assertEqual(report.status, "pending_signing")
        return report

    def test_a_signature_that_issues_the_report_at_once_closes_its_signing_task(self):
        report = self.issue()

        self.assertEqual(report.status, "issued")
        self.assertFalse(self.open_signing_task(report))
        self.assertEqual(len(self.signing_tasks(report, "done")), 1)

    def test_a_report_pending_digital_signing_keeps_its_signing_task_until_a_retry_issues_it(self):
        report = self.pending_report()
        task = self.open_signing_task(report)

        self.assertEqual(len(task), 1)
        self.smartca.down = False
        self.env.ref(SIGNING_JOB)._run_batch()

        self.assertEqual((report.status, task.status), ("issued", "done"))
        self.assertTrue(task.done_at)

    def test_a_report_pending_digital_signing_waits_in_the_to_do_list_of_its_signer(self):
        # Signing tasks go to the lab head role, which the signer holds.
        self.env.ref(SIGNING_TYPE).role_id = self.sole_lab_head(self.lab_head)
        self.complete()
        report = self.report()
        task = self.open_signing_task(report)
        task.assignee_id = False
        self.smartca.down = True

        self.sign(report)

        self.assertEqual(report.status, "pending_signing")
        self.assertEqual(self.open_signing_task(report), task)
        self.assertEqual(task.assignee_id, self.lab_head)

    def test_a_withdrawn_approval_keeps_the_signing_task_for_the_next_signature(self):
        report = self.pending_report()
        task = self.open_signing_task(report)

        self.as_person(report, self.lab_head).action_withdraw()

        self.assertEqual(report.status, "draft")
        self.assertEqual(self.open_signing_task(report), task)
        self.smartca.down = False
        self.sign(report)
        self.assertEqual((report.status, task.status), ("issued", "done"))

    def test_a_pending_report_whose_pdf_went_out_of_date_gets_a_fresh_signing_task(self):
        report = self.pending_report()
        task = self.open_signing_task(report)
        self.customer.name = "An Phu Water Joint Stock Company"

        self.env[MODEL_TEST_REPORT]._restart_stale_signing()

        fresh = self.open_signing_task(report)
        self.assertEqual((report.status, task.status), ("draft", "cancelled"))
        self.assertEqual(len(fresh), 1)
        self.assertNotEqual(fresh, task)
        self.assertIn("no longer matches", str(fresh.note))

    def test_a_pending_report_without_an_open_signing_task_gets_one_once(self):
        report = self.pending_report()
        self.open_signing_task(report).write({"status": "done"})
        reports = self.env[MODEL_TEST_REPORT]

        reports._open_pending_signing_tasks()
        reports._open_pending_signing_tasks()

        task = self.open_signing_task(report)
        self.assertEqual(len(task), 1)
        self.assertEqual((task.type_id.code, task.action), ("report_signing", SIGNING_ACTION))
