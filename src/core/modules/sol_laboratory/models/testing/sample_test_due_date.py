from datetime import UTC, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PERSON,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SAMPLE_TEST,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.models.testing.sample_test import MEASURABLE_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestDueDateBase
else:
    SampleTestDueDateBase = object

END_OF_DAY = time(23, 59, 59)
# Fields only the head of department sets, through Change Due Date and Use Automatic Due Date.
DUE_DATE_FIELDS = frozenset({"due_date", "due_date_reason"})


# Chỉ Tiêu Của Mẫu: the sample test's due date.
class SampleTestDueDate(models.Model, SampleTestDueDateBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # When the laboratory plans to finish the test: the end of the day, in the company's time zone, a safety margin
        # in working days before the request's expected date, worked out again when that date changes, unless the head of department
        # changed it by hand.
        due_date = fields.Datetime(compute="_compute_due_date", store=True, readonly=False)
        # Why the head of department changed the due date by hand; empty while it is worked out from the safety margin.
        due_date_reason = fields.Text(readonly=True, copy=False)
        # True when the due date the head changed is later than the one the request's expected date gives now.
        due_date_conflict = fields.Boolean(compute="_compute_due_date_conflict")
        # The due date the safety margin gives now, which Use Automatic Due Date puts back.
        automatic_due_date = fields.Datetime(compute="_compute_due_date_conflict")
        # True when the company's working calendar has no working time on the day of the due date.
        due_on_non_working_day = fields.Boolean(compute="_compute_due_on_non_working_day")
        # True when the current user is the Lab Head or heads the department testing the test, until its result is
        # entered.
        can_change_due_date = fields.Boolean(compute="_compute_can_change_due_date")

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            # A new test's due date comes from the safety margin.
            for vals in vals_list:
                for name in DUE_DATE_FIELDS:
                    vals.pop(name, None)
        return super().create(vals_list)

    def write(self, vals):
        if DUE_DATE_FIELDS & set(vals) and not self.env.su:
            raise UserError(self.env._("Change the due date of a sample test with Change Due Date."))
        return super().write(vals)

    @api.depends("sample_id.request_id.committed_date", "due_date_reason")
    def _compute_due_date(self):
        # A due date the head changed stays until the head clears it.
        for test, due_date in self.filtered(lambda test: not test.due_date_reason)._automatic_due_dates().items():
            test.due_date = due_date

    def _automatic_due_dates(self):
        """Each test's due date from the safety margin: the end of the day, in the laboratory's time zone, the margin in
        working days before the request's expected date; False without an expected date."""
        # The margin is read here and is not a dependency: changing it leaves due dates already stored.
        margin = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("safety_margin_days")
        requests = self.env[MODEL_TEST_REQUEST]
        due_dates = {}
        for test in self:
            expected = test.sudo().sample_id.request_id.committed_date
            due_dates[test] = expected and self._end_of_day(requests._working_days_before(expected, margin))
        return due_dates

    @api.model
    def _end_of_day(self, day):
        """The end of the date in the laboratory's time zone, so the due date does not depend on who saved the request,
        as a naive UTC moment."""
        zone = ZoneInfo(self.env.company.tz or "UTC")
        return datetime.combine(day, END_OF_DAY, tzinfo=zone).astimezone(UTC).replace(tzinfo=None)

    @api.depends("due_date", "due_date_reason", "sample_id.request_id.committed_date")
    def _compute_due_date_conflict(self):
        automatic_due_dates = self._automatic_due_dates()
        for test in self:
            automatic = automatic_due_dates[test]
            test.automatic_due_date = automatic
            test.due_date_conflict = bool(
                test.due_date_reason and test.due_date and automatic and test.due_date > automatic
            )

    @api.depends("due_date")
    def _compute_due_on_non_working_day(self):
        for test in self:
            test.due_on_non_working_day = bool(test.due_date) and not self._is_working_day(test.due_date)

    @api.model
    def _local_day(self, moment):
        """The date of the naive UTC moment in the laboratory's time zone."""
        return moment.replace(tzinfo=UTC).astimezone(ZoneInfo(self.env.company.tz or "UTC")).date()

    @api.model
    def _is_working_day(self, moment):
        """True when the company's working calendar has working time on the day of the naive UTC moment, in the
        laboratory's time zone. Company-wide time off counted as working time, such as a public holiday the
        administrator marked as a working day, leaves the day working. The scheduler reads the calendar the same way."""
        zone = ZoneInfo(self.env.company.tz or "UTC")
        day = self._local_day(moment)
        start, end = (
            datetime.combine(day + timedelta(days=offset), time.min, tzinfo=zone).astimezone(UTC).replace(tzinfo=None)
            for offset in (0, 1)
        )
        # Without a person, the scheduler gives the company calendar's working time.
        return bool(self.env[MODEL_MACHINE_BOOKING]._working_time(self.env[MODEL_PERSON], start, end))

    @api.depends_context("uid")
    @api.depends("status")
    def _compute_can_change_due_date(self):
        lab_head = self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        for test in self:
            test.can_change_due_date = test.status in MEASURABLE_STATUSES and (
                lab_head or self.env.user in test._testing_department().manager_id.user_id
            )

    def _change_due_date(self, due_date, reason, keep_at_risk=False):
        """The Lab Head or the head of the department testing the test changes its due date by hand, with a reason. It
        stays when the request's expected date changes, until the head clears it. A date the laboratory cannot meet is refused unless
        the head keeps it at risk: the plan then flags the test at risk, and nothing is reserved for it."""
        self.ensure_one()
        self._check_can_change_due_date()
        if not (reason or "").strip():
            raise UserError(self.env._("Give a reason for changing the due date."))
        check = self._check_due_date(due_date)
        if not check.feasible and not keep_at_risk:
            raise UserError(self.sudo()._unmet_message(check))
        self.sudo().write({"due_date": due_date, "due_date_reason": reason})
        self._sync_testing_task_deadline()

    def action_clear_due_date(self):
        """The head goes back to the due date worked out from the safety margin."""
        self._check_can_change_due_date()
        # Only a changed due date is worked out again; one set by the system stays.
        self.sudo().filtered("due_date_reason").due_date_reason = False
        self._sync_testing_task_deadline()

    def _sync_testing_task_deadline(self):
        """The open testing task of each test is due when the test is."""
        for test in self.sudo():
            task = test._testing_task()
            if task and task.deadline != test.due_date:
                task.deadline = test.due_date

    def _check_can_change_due_date(self):
        for test in self:
            if not test.can_change_due_date:
                raise UserError(
                    self.env._(
                        "Only the Lab Head or the head of the department testing %s changes its due date, until its "
                        "result is entered.",
                        test.display_name,
                    )
                )
