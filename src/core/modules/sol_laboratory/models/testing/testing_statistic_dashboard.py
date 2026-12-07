from datetime import date, timedelta
from typing import TYPE_CHECKING, Literal

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import SQL
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CUSTOMER,
    MODEL_DEPARTMENT,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_STATISTIC,
)
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REQUEST_READER_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_testing_statistic as TestingStatisticDashboardBase

    from odoo.orm.identifiers import IdType
else:
    TestingStatisticDashboardBase = object

# The sample tests that count in a period starting at %(start)s and ending at %(end)s: received, approved or reached
# before its end and neither approved nor cancelled before its start. A test belongs to the department of its latest
# testing task, or to the department of its way of testing before it has one.
TESTS_QUERY = """
WITH departments AS (
    SELECT DISTINCT ON (task.document_id) task.document_id AS sample_test_id, task.department_id,
           MIN(task.create_date) OVER (PARTITION BY task.document_id) AS reached_at
      FROM medilab_task task
     WHERE task.id IN (%(testing_tasks)s)
     ORDER BY task.document_id, task.id DESC
)
SELECT test.id, test.status, test.parameter_id, test.due_date, test.first_approved_at AS approved_at,
       test.cancelled_at, sample.id AS sample_id, sample.code, sample.received_at, request.customer_id,
       COALESCE(department.department_id, way.department_id) AS department_id, department.reached_at
  FROM medilab_sample_test test
  JOIN medilab_sample sample ON sample.id = test.sample_id
  JOIN medilab_test_request request ON request.id = sample.request_id
  LEFT JOIN departments department ON department.sample_test_id = test.id
  LEFT JOIN medilab_parameter_method way ON way.id = test.parameter_method_id
 WHERE (sample.received_at < %(end)s OR test.first_approved_at < %(end)s OR department.reached_at < %(end)s)
   AND (test.first_approved_at IS NULL OR test.first_approved_at >= %(start)s)
   AND (test.cancelled_at IS NULL OR test.cancelled_at >= %(start)s)
"""

# The bookings starting in the period, other than cancelled ones, by person and department.
BOOKINGS_QUERY = """
SELECT booking.person_id, booking.department_id, COUNT(*) AS bookings,
       SUM(EXTRACT(EPOCH FROM booking.ends_at - booking.starts_at) / 3600) AS hours
  FROM medilab_machine_booking booking
 WHERE booking.status != 'cancelled' AND booking.starts_at >= %(start)s AND booking.starts_at < %(end)s
   AND booking.person_id IS NOT NULL
 GROUP BY booking.person_id, booking.department_id
"""

DAY_SECONDS = 86400


# Thống Kê Thử Nghiệm
class TestingStatisticDashboard(models.Model, TestingStatisticDashboardBase):
    _inherit = MODEL_TESTING_STATISTIC

    @api.model
    def get_dashboard_data(self, date_from: str, date_to: str, department_id: "IdType | Literal[False]" = False):
        """The figures of the testing dashboard for the period from date_from to date_to, both ISO days, and the
        sample tests behind them, limited to the departments the person may read, or to department_id."""
        first, last = date.fromisoformat(date_from), date.fromisoformat(date_to)
        if last < first:
            raise UserError(self.env._("The period must end on or after its first day."))
        departments = self._dashboard_departments()
        if department_id:
            if departments is not None and department_id not in departments.ids:
                raise AccessError(self.env._("You cannot read the statistics of this department."))
            scope = [department_id]
        else:
            scope = departments.ids if departments is not None else None

        days = (last - first).days + 1
        previous_first, previous_last = first - timedelta(days=days), first - timedelta(days=1)
        start, end = self._dashboard_bounds(first, last)
        previous_start = self._dashboard_bounds(previous_first, previous_last)[0]
        now = fields.Datetime.now()

        rows = self._dashboard_tests(previous_start, end, scope)
        current = [row for row in rows if self._dashboard_counts(row, start, end)]
        previous = [row for row in rows if self._dashboard_counts(row, previous_start, start)]
        tests = self._dashboard_rows(current, start, end, now)
        visible = (
            departments
            if departments is not None
            else self.env[MODEL_DEPARTMENT].sudo().search(safe_eval(DEPARTMENT_DOMAIN))
        )
        return {
            "period": {
                "from": date_from,
                "to": date_to,
                "previous_from": previous_first.isoformat(),
                "previous_to": previous_last.isoformat(),
                "start": fields.Datetime.to_string(start),
                "end": fields.Datetime.to_string(end),
                "now": fields.Datetime.to_string(now),
                "moment": fields.Datetime.to_string(self._dashboard_moment(start, end, now)),
            },
            "departments": [{"id": dept.id, "name": dept.display_name} for dept in visible.sorted("name")],
            "all_departments": departments is None,
            "department_id": department_id or False,
            "kpis": {
                "current": self._dashboard_kpis(current, start, end, now),
                "previous": self._dashboard_kpis(previous, previous_start, start, now),
            },
            "tests": tests,
            "people": self._dashboard_people(start, end, scope),
        }

    @api.model
    def _dashboard_departments(self):
        """The departments the person reads statistics of; None for all of them."""
        scopes = self._user_scopes("read")
        if self.env.su or "all" in scopes:
            return None
        if "own_department" in scopes:
            return self.env.user.employee_id.department_id.sudo()
        raise AccessError(self.env._("You cannot read the testing statistics."))

    @api.model
    def _dashboard_bounds(self, first, last):
        """The start of the first day and of the day after the last, in the laboratory's time zone, in UTC."""
        sample = self.env[MODEL_SAMPLE]
        return sample._company_datetime(first, 0), sample._company_datetime(last + timedelta(days=1), 0)

    @api.model
    def _dashboard_tests(self, start, end, departments):
        tasks = self.env[MODEL_TASK].sudo()
        testing_tasks = tasks._search(tasks._testing_domain()).subselect()
        self.env.flush_all()
        self.env.cr.execute(SQL(TESTS_QUERY, start=start, end=end, testing_tasks=testing_tasks))
        rows = self.env.cr.dictfetchall()
        if departments is not None:
            rows = [row for row in rows if row["department_id"] in departments]
        return rows

    @api.model
    def _dashboard_counts(self, row, start, end):
        """Whether the test counts in the period: received or approved in it, or in progress during it."""
        if (row["approved_at"] and row["approved_at"] < start) or (row["cancelled_at"] and row["cancelled_at"] < start):
            return False
        return bool(
            self._within(row["received_at"], start, end)
            or self._within(row["approved_at"], start, end)
            or (row["reached_at"] and row["reached_at"] < end)
        )

    @api.model
    def _within(self, moment, start, end):
        return bool(moment) and start <= moment < end

    @api.model
    def _open_at(self, row, moment):
        """Whether the test reached its department and was neither approved nor cancelled at the moment."""
        return bool(
            row["reached_at"]
            and row["reached_at"] < moment
            and not (row["approved_at"] and row["approved_at"] < moment)
            and not (row["cancelled_at"] and row["cancelled_at"] < moment)
        )

    @api.model
    def _dashboard_moment(self, start, end, now):
        """When in-progress and overdue tests are counted: the end of the period, or now while it lasts."""
        return min(end, max(now, start))

    @api.model
    def _dashboard_kpis(self, rows, start, end, now):
        moment = self._dashboard_moment(start, end, now)
        completed = [row for row in rows if self._within(row["approved_at"], start, end)]
        timed = [row for row in completed if row["received_at"]]
        open_rows = [row for row in rows if self._open_at(row, moment)]
        on_time = [row for row in completed if row["due_date"] and row["approved_at"] <= row["due_date"]]
        return {
            "received": sum(1 for row in rows if self._within(row["received_at"], start, end)),
            "samples_received": len({row["sample_id"] for row in rows if self._within(row["received_at"], start, end)}),
            "timed": len(timed),
            "completed": len(completed),
            "in_progress": len(open_rows),
            "overdue": sum(1 for row in open_rows if row["due_date"] and row["due_date"] < moment),
            "tat_days": (
                sum((row["approved_at"] - row["received_at"]).total_seconds() for row in timed)
                / len(timed)
                / DAY_SECONDS
                if timed
                else None
            ),
            "on_time": 100.0 * len(on_time) / len(completed) if completed else None,
        }

    @api.model
    def _dashboard_rows(self, rows, start, end, now):
        """The tests as the page lists them, with what each counts as in the period."""
        moment = self._dashboard_moment(start, end, now)
        show_customer = self.env.user.has_group(TEST_REQUEST_READER_GROUP)
        names = self._dashboard_names(rows, show_customer)
        statuses = dict(self.env[MODEL_SAMPLE_TEST]._fields["status"]._description_selection(self.env))
        result = []
        for row in rows:
            received, approved, due = row["received_at"], row["approved_at"], row["due_date"]
            is_open = self._open_at(row, moment)
            overdue = is_open and bool(due) and due < moment
            result.append(
                {
                    "id": row["id"],
                    "sample_id": row["sample_id"],
                    "code": row["code"],
                    "sample_name": names["samples"].get(row["sample_id"], "") if show_customer else "",
                    "customer": names["customers"].get(row["customer_id"], "") if show_customer else "",
                    "parameter": names["parameters"].get(row["parameter_id"], ""),
                    "department_id": row["department_id"] or False,
                    "department": names["departments"].get(row["department_id"], ""),
                    "status": row["status"],
                    "status_label": statuses.get(row["status"], row["status"]),
                    "received_at": self._dashboard_datetime(received),
                    "due_date": self._dashboard_datetime(due),
                    "approved_at": self._dashboard_datetime(approved),
                    "cancelled_at": self._dashboard_datetime(row["cancelled_at"]),
                    "reached_at": self._dashboard_datetime(row["reached_at"]),
                    "is_received": self._within(received, start, end),
                    "is_completed": self._within(approved, start, end),
                    "is_open": is_open,
                    "is_overdue": overdue,
                    "on_time": bool(due and approved and approved <= due)
                    if self._within(approved, start, end)
                    else None,
                    "days_overdue": (moment - due).total_seconds() / DAY_SECONDS if overdue else 0,
                    "tat_days": (approved - received).total_seconds() / DAY_SECONDS if approved and received else None,
                    "target_days": (due - received).total_seconds() / DAY_SECONDS if due and received else None,
                }
            )
        return result

    @api.model
    def _dashboard_names(self, rows, show_customer):
        """The names the rows show, read once per record in the person's language."""

        def names_of(model, ids):
            records = self.env[model].sudo().browse(sorted({record_id for record_id in ids if record_id}))
            return {record.id: record.display_name for record in records}

        samples, customers = {}, {}
        if show_customer:
            samples = {
                sample.id: sample.customer_sample_name
                for sample in self.env[MODEL_SAMPLE].sudo().browse(sorted({row["sample_id"] for row in rows}))
            }
            customers = names_of(MODEL_CUSTOMER, (row["customer_id"] for row in rows))
        return {
            "samples": samples,
            "customers": customers,
            "parameters": names_of(MODEL_TEST_PARAMETER, (row["parameter_id"] for row in rows)),
            "departments": names_of(MODEL_DEPARTMENT, (row["department_id"] for row in rows)),
        }

    @api.model
    def _dashboard_datetime(self, moment):
        return fields.Datetime.to_string(moment) if moment else False

    @api.model
    def _dashboard_people(self, start, end, departments):
        """Each person's bookings and booked hours in the period."""
        self.env.cr.execute(SQL(BOOKINGS_QUERY, start=start, end=end))
        rows = [row for row in self.env.cr.dictfetchall() if departments is None or row["department_id"] in departments]
        totals = {}
        for row in rows:
            person = totals.setdefault(row["person_id"], {"bookings": 0, "hours": 0.0})
            person["bookings"] += row["bookings"]
            person["hours"] += float(row["hours"] or 0)
        people = self.env[MODEL_PERSON].sudo().browse(sorted(totals))
        return sorted(
            (
                {
                    "id": person.id,
                    "name": person.display_name,
                    "bookings": totals[person.id]["bookings"],
                    "hours": totals[person.id]["hours"],
                }
                for person in people
            ),
            key=lambda person: (-person["hours"], person["name"]),
        )
