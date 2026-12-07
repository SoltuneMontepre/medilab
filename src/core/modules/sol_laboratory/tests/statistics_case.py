from datetime import datetime

from odoo.tools import SQL

from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING

DUE = datetime(2026, 10, 9, 17, 0)
REACHED = datetime(2026, 10, 1)


class StatisticsCase(ResultCase):
    """In October 2026, in UTC: the department approves lead on time after 4 days and holds a booking of an hour;
    Microbiology approves arsenic late after a retest; a third test stays open past its due date and a fourth is
    cancelled after it. A fifth test is due too, but its sample never reached a department."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = "UTC"
        cls.arsenic = cls.add_test()
        cls.reception(cls.sample, datetime(2026, 10, 2, 8, 0))
        cls.due(cls.test, DUE)
        cls.due(cls.arsenic, DUE)
        cls.lead = cls.enter()
        cls.sign(cls.lead, datetime(2026, 10, 6, 8, 0))

        rejected = cls.enter(test=cls.arsenic)
        cls.send(rejected)
        cls.as_person(rejected, cls.head).action_reject("The blank read above the limit of detection.")
        cls.entered(rejected, datetime(2026, 10, 3, 8, 0))
        retest = cls.enter(test=cls.arsenic)
        cls.entered(retest, datetime(2026, 10, 8, 8, 0))
        cls.sign(retest, datetime(2026, 10, 12, 8, 0))
        # Finished tasks cannot be moved, so Microbiology takes arsenic over in the database.
        cls.sql(
            "UPDATE medilab_task SET department_id = %s WHERE document_model = %s AND document_id = %s",
            cls.microbiology.id,
            cls.arsenic._name,
            cls.arsenic.id,
        )

        cls.overdue = cls.new_test(DUE)
        cls.testing_task(cls.overdue, cls.tester)
        cls.cancelled = cls.new_test(DUE)
        cls.testing_task(cls.cancelled, cls.tester)
        cls.as_person(cls.cancelled, cls.head).action_cancel("The bottle leaked.")
        cls.unreached = cls.new_test(DUE)
        tests = (cls.test.id, cls.arsenic.id, cls.overdue.id, cls.cancelled.id, cls.unreached.id)
        cls.sql("UPDATE medilab_sample_test SET create_date = %s WHERE id IN %s", REACHED, tests)
        # Each test reached its department on the first day.
        cls.sql(
            "UPDATE medilab_task SET create_date = %s WHERE document_model = %s AND document_id IN %s",
            REACHED,
            cls.test._name,
            tests,
        )
        cls.sql(
            "UPDATE medilab_sample_test SET cancelled_at = %s WHERE id = %s", datetime(2026, 10, 15), cls.cancelled.id
        )
        cls.booking(datetime(2026, 10, 5, 8, 0), "done")

    @classmethod
    def booking(cls, starts_at, status):
        """An hour's booking of lead by the tester."""
        return (
            cls.env[MODEL_MACHINE_BOOKING]
            .sudo()
            .create(
                {
                    "machine_id": cls.fast.id,
                    "sample_test_id": cls.test.id,
                    "task_id": cls.task.id,
                    "person_id": cls.tester.id,
                    "starts_at": starts_at,
                    "ends_at": starts_at.replace(hour=starts_at.hour + 1),
                    "status": status,
                }
            )
        )

    @classmethod
    def sql(cls, query, *args):
        """Date records in the database, after the writes still pending, which would overwrite it."""
        cls.env.flush_all()
        cls.env.cr.execute(SQL(query, *args))
        cls.env.invalidate_all()

    @classmethod
    def reception(cls, sample, at):
        cls.sql("UPDATE medilab_sample SET received_at = %s WHERE id = %s", at, sample.id)

    @classmethod
    def due(cls, test, at):
        cls.sql("UPDATE medilab_sample_test SET due_date = %s WHERE id = %s", at, test.id)

    @classmethod
    def entered(cls, result, at):
        cls.sql("UPDATE medilab_test_result SET entered_at = %s WHERE id = %s", at, result.id)

    @classmethod
    def sign(cls, result, at):
        """The tester sends the result and the head approves it; both signatures and the test's first approval are
        dated at the approval."""
        cls.send(result)
        cls.approve(result)
        cls.sql(
            "UPDATE medilab_signature SET create_date = %s WHERE document_model = %s AND document_id = %s",
            at,
            result._name,
            result.id,
        )
        cls.sql("UPDATE medilab_sample_test SET first_approved_at = %s WHERE id = %s", at, result.sample_test_id.id)
