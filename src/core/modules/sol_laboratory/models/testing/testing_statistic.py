from datetime import date, timedelta
from typing import TYPE_CHECKING

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.tools import SQL, date_utils

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MACHINE_BOOKING,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_RESULT,
    MODEL_TESTING_STATISTIC,
)
from odoo.addons.sol_laboratory.constants.statistics import STATISTICS_FROM, STATISTICS_MONTHS, STATISTICS_TO

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_testing_statistic as TestingStatisticBase
else:
    TestingStatisticBase = object

# One row per fact of the period: a sample test approved in it, a sample test overdue at the end of one of its months,
# a retest entered in it and a booking starting in it. A sample test belongs to the department of its latest testing
# task. It is completed when it is first approved, which the lab head sending its result back or a correction does not
# move. It is overdue at a month's end when its due date has passed, it reached a department by then, and it was
# neither approved nor cancelled by then; a test whose sample its department has not scanned, is on hold or waits for
# payment has reached none. A row's id is its source's id and kind, times one more than the number of month ends,
# plus the month end an overdue row counts at.
# ponytail: the CTEs read every task and test for each read; bound them by the period if reports slow down.
QUERY = """
WITH departments AS (
    SELECT DISTINCT ON (task.document_id) task.document_id AS sample_test_id, task.department_id,
           MIN(task.create_date) OVER (PARTITION BY task.document_id) AS reached_at
      FROM medilab_task task
     WHERE task.id IN (%(testing_tasks)s)
     ORDER BY task.document_id, task.id DESC
),
tests AS (
    SELECT test.id, test.due_date, test.cancelled_at, test.first_approved_at AS approved_at, sample.received_at,
           department.department_id, department.reached_at
      FROM medilab_sample_test test
      JOIN medilab_sample sample ON sample.id = test.sample_id
      LEFT JOIN departments department ON department.sample_test_id = test.id
)
SELECT (test.id::bigint * 4) * %(slots)s AS id, 'completed' AS kind, test.approved_at AS date, test.department_id,
       NULL::integer AS person_id, test.id AS sample_test_id, 1 AS completed,
       100.0 * (test.approved_at <= test.due_date)::int AS on_time,
       EXTRACT(EPOCH FROM test.approved_at - test.received_at) / 86400 AS turnaround_days,
       0 AS overdue, 0 AS retests, 0 AS bookings, 0.0 AS booked_hours
  FROM tests test
 WHERE test.approved_at >= %(start)s AND test.approved_at < %(end)s
UNION ALL
SELECT (test.id::bigint * 4 + 1) * %(slots)s + snapshot.position, 'overdue', snapshot.at - INTERVAL '1 second',
       test.department_id, NULL, test.id, 0, NULL, NULL, 1, 0, 0, 0.0
  FROM tests test
  JOIN unnest(%(snapshots)s::timestamp[]) WITH ORDINALITY AS snapshot(at, position)
    ON test.due_date < snapshot.at
   AND test.reached_at < snapshot.at
   AND (test.approved_at IS NULL OR test.approved_at >= snapshot.at)
   AND (test.cancelled_at IS NULL OR test.cancelled_at >= snapshot.at)
UNION ALL
SELECT (result.id::bigint * 4 + 2) * %(slots)s, 'retest', result.entered_at, test.department_id, NULL, test.id,
       0, NULL, NULL, 0, 1, 0, 0.0
  FROM medilab_test_result result
  JOIN tests test ON test.id = result.sample_test_id
 WHERE result.replaces_id IS NULL
   AND result.entered_at >= %(start)s AND result.entered_at < %(end)s
   AND EXISTS (
        SELECT 1
          FROM medilab_test_result earlier
         WHERE earlier.sample_test_id = result.sample_test_id
           AND earlier.replaces_id IS NULL
           AND (earlier.entered_at, earlier.id) < (result.entered_at, result.id)
       )
UNION ALL
SELECT (booking.id::bigint * 4 + 3) * %(slots)s, 'booking', booking.starts_at, booking.department_id, booking.person_id,
       booking.sample_test_id, 0, NULL, NULL, 0, 0, 1, EXTRACT(EPOCH FROM booking.ends_at - booking.starts_at) / 3600
  FROM medilab_machine_booking booking
 WHERE booking.status != 'cancelled' AND booking.starts_at >= %(start)s AND booking.starts_at < %(end)s
"""


# Thống Kê Thử Nghiệm
class TestingStatistic(models.Model, TestingStatisticBase):
    _name = MODEL_TESTING_STATISTIC
    _inherit = [MODEL_PERMISSION_MIXIN]
    _description = "Testing Statistics"
    _auto = False
    _order = "date desc, id"
    _permission_actions = ("read",)
    _depends = {
        MODEL_TASK: [
            "action",
            "create_date",
            "department_id",
            "document_id",
            "document_model",
            "linked_by_system",
            "type_id",
        ],
        MODEL_TASK_TYPE: ["action", "document_model", "trigger"],
        MODEL_TEST_RESULT: ["entered_at", "replaces_id", "sample_test_id"],
        MODEL_SAMPLE_TEST: ["cancelled_at", "due_date", "first_approved_at", "sample_id"],
        MODEL_SAMPLE: ["received_at"],
        MODEL_MACHINE_BOOKING: ["department_id", "ends_at", "person_id", "sample_test_id", "starts_at", "status"],
    }

    if not TYPE_CHECKING:
        # What the row counts: an approved sample test, an overdue one, a retest or a booking.
        kind = fields.Selection(
            [("completed", "Completed"), ("overdue", "Overdue"), ("retest", "Retest"), ("booking", "Booking")],
            readonly=True,
        )
        # When it happened: the approval, the last moment of the month an overdue test is counted at, the retest's
        # entry or the booking's start.
        date = fields.Datetime(readonly=True)
        # The department testing the sample test, or holding the booking.
        department_id = fields.Many2one(MODEL_DEPARTMENT, string="Department", readonly=True)
        # The person booked; empty for the other rows.
        person_id = fields.Many2one(MODEL_PERSON, string="Person", readonly=True)
        # The sample test counted.
        sample_test_id = fields.Many2one(MODEL_SAMPLE_TEST, string="Sample Test", readonly=True)
        # 1 for a sample test first approved in the period.
        completed = fields.Integer(readonly=True)
        # 100 for a test approved by its due date, 0 for one approved later; averaged into the on-time share.
        on_time = fields.Float(string="On Time (%)", aggregator="avg", readonly=True)
        # Days from the sample's receipt to the test's approval; averaged.
        turnaround_days = fields.Float(string="Receipt to Approval (Days)", aggregator="avg", readonly=True)
        # 1 for a sample test that reached a department and was due before the end of a month of the period, but was
        # neither approved nor cancelled by then.
        overdue = fields.Integer(readonly=True)
        # 1 for a result entered after an earlier one of the same sample test.
        retests = fields.Integer(readonly=True)
        # 1 for a booking starting in the period.
        bookings = fields.Integer(readonly=True)
        # Hours the booking holds its machine.
        booked_hours = fields.Float(readonly=True)

    @property
    def _table_sql(self):
        # The query replaces the table; Odoo's table SQL carries the _depends fields to save before reading.
        start, end = self._period_bounds()
        tasks = self.env[MODEL_TASK].sudo()
        testing_tasks = tasks._search(tasks._testing_domain()).subselect()
        month_ends = self._month_ends()
        return SQL(
            "(%s)",
            SQL(
                QUERY,
                start=start,
                end=end,
                snapshots=month_ends,
                slots=len(month_ends) + 1,
                testing_tasks=testing_tasks,
            ),
            to_flush=super()._table_sql._sql_tuple[2],
        )

    @api.model
    def _period(self):
        """The first and last day of the period in the context; without one, the last months in the laboratory's
        time zone, the current one included."""
        context = self.env.context
        if context.get(STATISTICS_FROM) and context.get(STATISTICS_TO):
            return date.fromisoformat(context[STATISTICS_FROM]), date.fromisoformat(context[STATISTICS_TO])
        today = self.env[MODEL_SAMPLE]._company_today()
        first = date_utils.start_of(today - relativedelta(months=STATISTICS_MONTHS - 1), "month")
        return first, date_utils.end_of(today, "month")

    @api.model
    def _period_bounds(self):
        """The start of the period's first day and of the day after its last, in the laboratory's time zone, in UTC."""
        first, last = self._period()
        return tuple(self.env[MODEL_SAMPLE]._company_datetime(day, 0) for day in (first, last + timedelta(days=1)))

    @api.model
    def _month_ends(self):
        """When overdue tests are counted, in UTC: the end of each month of the period and the end of the period, the
        ones still to come replaced by now."""
        first, last = self._period()
        days = []
        month = date_utils.start_of(first, "month") + relativedelta(months=1)
        while month <= last:
            days.append(month)
            month += relativedelta(months=1)
        days.append(last + timedelta(days=1))
        now = fields.Datetime.now()
        ends = [self.env[MODEL_SAMPLE]._company_datetime(day, 0) for day in days]
        passed = [end for end in ends if end <= now]
        if len(passed) < len(ends) and self._period_bounds()[0] < now and now not in passed:
            passed.append(now)
        return passed
