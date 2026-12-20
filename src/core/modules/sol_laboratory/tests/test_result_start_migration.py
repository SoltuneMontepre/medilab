from datetime import timedelta
from pathlib import Path

from freezegun import freeze_time

from odoo.modules.module import load_script
from odoo.tests import tagged
from odoo.tools import SQL

from .plan_proposals import PlanProposesOnly
from .result_case import ResultCase
from .scheduling_case import MONDAY

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.115.0" / "post-migrate.py"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestResultStartMigration(PlanProposesOnly, ResultCase):
    """Before results entered early started at their entry, they took their booking's later start, and the finished
    booking kept its tester's event at the slot it never used."""

    def migrate(self):
        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.113.0")
        self.env.invalidate_all()

    def as_before(self, table, record, **values):
        """The record as the code before the fix left it, written past its own rules."""
        assignments = SQL(", ").join(SQL("%s = %s", SQL.identifier(name), value) for name, value in values.items())
        self.env.cr.execute(SQL("UPDATE %s SET %s WHERE id = %s", SQL.identifier(table), assignments, record.id))
        record.invalidate_recordset()

    def test_only_unsigned_early_results_and_bookings_finished_before_their_slot_are_repaired_and_only_once(self):
        early, inside = self.schedule(self.test, self.tester), self.schedule(self.add_test(), self.tester)
        signed_test = self.add_test()
        signed_booking = self.schedule(signed_test, self.tester)
        entered = early.starts_at - timedelta(hours=11)
        with freeze_time(entered):
            unsigned, signed = self.enter(), self.enter(test=signed_test)
            self.send(signed)
        for result, booking in ((unsigned, early), (signed, signed_booking)):
            self.as_before(result._table, result, started_at=booking.starts_at)
        self.as_before(early._table, early, status="done", finished_at=entered)
        self.as_before(inside._table, inside, status="done", finished_at=inside.starts_at + timedelta(minutes=10))
        early_event, inside_event = early.calendar_event_id, inside.calendar_event_id
        signed_start = signed.started_at
        self.assertTrue(early_event and inside_event)

        for run in (1, 2):
            with self.subTest(run=run):
                self.migrate()

                self.assertEqual(unsigned.started_at, unsigned.entered_at)
                self.assertEqual(signed.started_at, signed_start)
                self.assertNotEqual(signed.started_at, signed.entered_at)
                self.assertFalse(early.calendar_event_id | early_event.exists())
                self.assertEqual(inside.calendar_event_id, inside_event)
                self.assertTrue(inside_event.exists())
