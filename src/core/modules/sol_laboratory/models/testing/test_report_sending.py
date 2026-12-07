from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING, Literal
from zoneinfo import ZoneInfo

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_PERSON,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_TEST_REPORT_PICKUP,
    EVENT_TEST_REPORT_PICKUP_EXPECTED,
    EVENT_TEST_REPORT_TO_DELIVER,
    EVENT_TEST_REPORT_TO_POST,
)
from odoo.addons.sol_laboratory.constants.settings import PICKUP_REMINDER_HOURS
from odoo.addons.sol_laboratory.constants.tasks import (
    POST_ACTION,
    REPORT_ISSUED_TRIGGER,
    REPORT_POST_TRIGGER,
    START_DELIVERY_ACTION,
    START_DELIVERY_METHODS,
)
from odoo.addons.sol_laboratory.models.testing.test_report import ISSUED_STATUSES
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportSendingBase
else:
    TestReportSendingBase = object

# The delivery tasks of a report: Sales' task to start it and the posting task of sample delivery staff.
DELIVERY_ACTIONS = (START_DELIVERY_ACTION, POST_ACTION)


# Phiếu Kết Quả: the delivery of an issued report, which Sales starts by e-mail, in person or by post, and sample
# delivery staff finish for a report collected in person or posted.
class TestReportSending(models.Model, TestReportSendingBase):
    _inherit = MODEL_TEST_REPORT

    if not TYPE_CHECKING:
        # When the delivery of the issued report was started.
        delivery_started_at = fields.Datetime(readonly=True, copy=False)
        # Person who started the delivery.
        delivery_started_by_id = fields.Many2one(
            MODEL_PERSON, string="Started By", readonly=True, copy=False, ondelete="restrict"
        )
        # When the customer agreed to collect the report at the laboratory; empty for a pickup without an appointment.
        pickup_at = fields.Datetime(string="Pickup Appointment", readonly=True, copy=False)
        # True once the customer and the laboratory were reminded of the pickup appointment, or were told of it too
        # late for a reminder.
        pickup_reminded = fields.Boolean(readonly=True, copy=False)
        # Where the delivery of the issued report stands.
        delivery_stage = fields.Selection(
            [
                ("waiting", "Not Started"),
                ("pickup", "Waiting for Pickup"),
                ("posting", "Posting"),
                ("sent", "Sent"),
            ],
            compute="_compute_delivery_stage",
            compute_sudo=True,
        )
        # Whole days an issued report has waited since it was issued, until it is sent.
        waiting_days = fields.Integer(string="Days Waiting", compute="_compute_waiting", compute_sudo=True)
        # True while the issued report has waited more days than the setting.
        delivery_late = fields.Boolean(
            string="Late", compute="_compute_waiting", compute_sudo=True, search="_search_delivery_late"
        )
        # Staff member who claimed the posting task of a postal delivery.
        posting_by_id = fields.Many2one(MODEL_PERSON, string="Claimed By", compute="_compute_posting_by_id")
        # True when the current user may start the delivery now.
        can_start_delivery = fields.Boolean(compute="_compute_can_start_delivery")
        # True when the current user may record the delivery now.
        can_record_delivery = fields.Boolean(compute="_compute_can_record_delivery")

    @api.depends("status", "delivery_started_at", "delivery_method")
    def _compute_delivery_stage(self):
        for report in self:
            if report.status == "delivered":
                report.delivery_stage = "sent"
            elif report.status != "issued":
                report.delivery_stage = False
            elif not report.delivery_started_at:
                report.delivery_stage = "waiting"
            else:
                report.delivery_stage = "posting" if report.delivery_method == "post" else "pickup"

    @api.depends("status", "issued_at")
    def _compute_waiting(self):
        late_days = self._late_days()
        today = self._laboratory_day(fields.Datetime.now())
        for report in self:
            if report.status != "issued" or not report.issued_at:
                report.waiting_days = 0
                report.delivery_late = False
                continue
            report.waiting_days = (today - report._laboratory_day(report.issued_at)).days
            report.delivery_late = report.waiting_days > late_days

    def _search_delivery_late(self, operator, value):
        if operator not in ("=", "!=") or not isinstance(value, bool):
            return NotImplemented
        # Late once the laboratory's day of issue is before the day the setting counts back from today.
        zone = ZoneInfo(self.env.company.tz or "UTC")
        last_day = self._laboratory_day(fields.Datetime.now()) - timedelta(days=self._late_days())
        cutoff = datetime.combine(last_day, time.min, tzinfo=zone).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        late = Domain("status", "=", "issued") & Domain("issued_at", "<", cutoff)
        return late if (operator == "=") == value else ~late

    def _late_days(self):
        return self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("report_delivery_late_days")

    def _compute_posting_by_id(self):
        tasks = self.env[MODEL_TASK]
        for report in self:
            report.posting_by_id = tasks._system_tasks_of(report, POST_ACTION).assignee_id[:1]

    def _compute_can_start_delivery(self):
        for report in self:
            report.can_start_delivery = not report._start_delivery_refusal() and report._may_start_delivery()

    def _compute_can_record_delivery(self):
        person = self.env[MODEL_PERSON]._current()
        may_deliver = self._has_permission("deliver")
        for report in self:
            report.can_record_delivery = (
                may_deliver
                and report.status == "issued"
                and bool(report.delivery_started_at)
                and (report.delivery_method != "post" or report.posting_by_id == person)
            )

    def _may_start_delivery(self):
        """Whether the current user may start the delivery of the report; without Sales, those who deliver reports do."""
        return self._has_permission("deliver")

    def _check_start_delivery(self):
        for report in self:
            if not report._may_start_delivery():
                raise UserError(self.env._("You cannot start the delivery of %s.", report.sudo().display_name))

    def _start_delivery_refusal(self):
        """Why the delivery of the report cannot start now; empty when it can."""
        self.ensure_one()
        report = self.sudo()
        if report.status != "issued" or not report.attachment_id:
            return self.env._("Only an issued report not delivered yet can be delivered: %s", report.display_name)
        if report.delivery_started_at:
            return self.env._("The delivery of %s is already started.", report.display_name)
        return ""

    def action_open_delivery_start(self):
        """Ask the method, the recipient and the address or pickup appointment of the delivery."""
        self.ensure_one()
        self._check_start_delivery()
        refusal = self._start_delivery_refusal()
        if refusal:
            raise UserError(refusal)
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "sol_laboratory.action_medilab_test_report_delivery_start"
        )
        action["context"] = {"default_report_id": self.id}
        return action

    def _start_delivery(
        self,
        method: str | Literal[False],
        recipient,
        note: str | Literal[False] = False,
        pickup_at: datetime | Literal[False] = False,
    ):
        """Start the delivery of the issued report: an e-mail delivery is sent at once, an in-person one waits for the
        customer to collect the report, and a postal one gives sample delivery staff a posting task."""
        self.ensure_one()
        self._check_start_delivery()
        refusal = self._start_delivery_refusal()
        if refusal:
            raise UserError(refusal)
        person = self.env[MODEL_PERSON]._current()
        if not person:
            raise UserError(self.env._("Only a person can start a delivery."))
        if method not in START_DELIVERY_METHODS:
            raise UserError(self.env._("Deliver the report by e-mail, in person or by post."))
        if not recipient:
            raise UserError(self.env._("Choose who receives the report."))
        if method == "email" and (not recipient.email or recipient.email_bounced):
            raise UserError(self.env._("%s has no email address to send the report to.", recipient.display_name))
        if method == "post" and not (note or "").strip():
            raise UserError(self.env._("Give the postal address the report is sent to."))
        appointment = fields.Datetime.to_datetime(pickup_at) if method == "in_person" and pickup_at else None
        now = fields.Datetime.now()
        if appointment and appointment < now:
            raise UserError(self.env._("The pickup appointment is in the past."))
        report = self.sudo()
        report.request_id.write(
            {
                "delivery_method": method,
                "report_recipient_id": recipient.id,
                **({"delivery_note": note} if method == "post" or note else {}),
            }
        )
        report.write(
            {
                "delivery_started_at": now,
                "delivery_started_by_id": person.id,
                "pickup_at": appointment or False,
                # An appointment within the reminder's lead is told once, when the delivery starts.
                "pickup_reminded": appointment is not None
                and appointment - timedelta(hours=PICKUP_REMINDER_HOURS) <= now,
            }
        )
        self.env[MODEL_TASK]._close_for_document(report, START_DELIVERY_ACTION)
        if method == "email":
            self._record_delivery()
        elif method == "post":
            report._create_posting_task()
        else:
            report._notify_pickup()

    def _check_deliverable(self):
        """A delivery is recorded once Sales started it; a postal one only by the staff member who claimed its posting
        task."""
        super()._check_deliverable()
        person = self.env[MODEL_PERSON]._current()
        for report in self.sudo():
            if not report.delivery_started_at:
                raise UserError(self.env._("The delivery of %s is not started yet.", report.display_name))
            if report.delivery_method == "post" and report.posting_by_id != person:
                raise UserError(
                    self.env._(
                        "Only the staff member who claimed the posting task of %s records its delivery.",
                        report.display_name,
                    )
                )

    def _record_delivery(self, received_by_name=None, delivered_at=None):
        super()._record_delivery(received_by_name, delivered_at)
        tasks = self.env[MODEL_TASK]
        for report in self.sudo():
            tasks._close_for_document(report, POST_ACTION)

    def action_revoke_delivery(self):
        result = super().action_revoke_delivery()
        self.sudo()._reopen_posting_task()
        return result

    def _reopen_posting_task(self):
        """A revoked postal delivery goes back to the staff member who claimed its posting task; one posted before
        posting tasks existed gets a new task in the queue of sample delivery staff."""
        for report in self.filtered(lambda item: item.status == "issued" and item.delivery_method == "post"):
            task = (
                self.env[MODEL_TASK]
                .sudo()
                .search(
                    [
                        ("document_model", "=", report._name),
                        ("document_id", "=", report.id),
                        ("action", "=", POST_ACTION),
                        ("status", "=", "done"),
                    ],
                    order="done_at desc, id desc",
                    limit=1,
                )
            )
            if task:
                task.write({"status": "assigned", "done_at": False})
            else:
                report._create_posting_task()

    def _issue(self, attachment):
        already_issued = self.sudo().status in ISSUED_STATUSES
        result = super()._issue(attachment)
        if not already_issued:
            report = self.sudo()
            tasks = self.env[MODEL_TASK]
            for action in DELIVERY_ACTIONS:
                tasks._cancel_for_document(report.replaces_id, action)
            report._create_delivery_task()
        return result

    def _create_delivery_task(self, notify=True):
        """Give Sales a task to start the delivery of the issued report, and tell whoever has it, once."""
        self.ensure_one()
        tasks = self.env[MODEL_TASK]
        if tasks._system_tasks_of(self, START_DELIVERY_ACTION):
            return
        task = tasks._create_for_event(REPORT_ISSUED_TRIGGER, document=self)
        assignee = self._delivery_task_assignee()
        if task and assignee:
            task.write({"assignee_id": assignee.id, "assigned_by_id": assignee.id, "status": "assigned"})
        if not notify:
            return
        people = task.assignee_id or self._role_holders(task.type_id[:1])
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TEST_REPORT_TO_DELIVER,
            self._delivery_notice_document(),
            f"test_report:{self.id}:to_deliver",
            lambda env: env._(
                "Report %(report)s of %(customer)s is issued. Start its delivery.",
                report=self.code,
                customer=self.request_id.customer_id.name,
            ),
            subject=self.code,
            partners=people.user_id.partner_id,
        )

    def _delivery_task_assignee(self):
        """The person whose to-do list the task to start the delivery goes to; nobody, so it waits in its queue."""
        return self.env[MODEL_PERSON]

    def _delivery_notice_document(self):
        """The document the notice to start the delivery is about, which opens where the delivery is started."""
        return self

    @api.model
    def _role_holders(self, task_type):
        """The active people of the role a task type routes to; nobody when it routes elsewhere."""
        if task_type.route != "role":
            return self.env[MODEL_PERSON]
        return task_type.role_id.sudo().person_ids.filtered(lambda person: person.active and person.user_id)

    def _create_posting_task(self):
        self.ensure_one()
        recipient = self.recipient_id
        phone = recipient.phone or recipient.parent_id.phone

        def note(lang):
            env = self.with_context(lang=lang).env
            lines = [env._("Recipient: %s", recipient.display_name)]
            if phone:
                lines.append(env._("Phone: %s", phone))
            lines.append(env._("Postal address: %s", self.delivery_note))
            return "\n".join(lines)

        tasks = self.env[MODEL_TASK]._create_for_event(
            REPORT_POST_TRIGGER, document=self, note=in_every_language(self.env, note)
        )
        people = self.env[MODEL_PERSON]
        for task in tasks:
            people |= task.assignee_id or self._role_holders(task.type_id)
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TEST_REPORT_TO_POST,
            self.sudo(),
            f"test_report:{self.id}:to_post",
            lambda env: env._(
                "Report %(report)s of %(customer)s is ready to post.",
                report=self.code,
                customer=self.request_id.customer_id.name,
            ),
            subject=self.code,
            partners=people.user_id.partner_id,
        )

    def _notify_pickup(self, reminder=False):
        """Tell the recipient that the report waits for them at the laboratory, and, with an appointment, the people who
        deliver reports, once when the delivery starts and once as the reminder."""
        self.ensure_one()
        messages = self.env[MODEL_MAIL_MESSAGE]
        moment = self.pickup_at
        stage = "reminder" if reminder else "started"
        customer = self.request_id.customer_id.name

        def customer_text(env):
            if reminder:
                return env._(
                    "Reminder: report %(report)s waits for you at the laboratory on %(time)s.",
                    report=self.code,
                    time=notice_datetime(env, moment),
                )
            if moment:
                return env._(
                    "Report %(report)s is ready to collect at the laboratory on %(time)s.",
                    report=self.code,
                    time=notice_datetime(env, moment),
                )
            return env._("Report %s is ready to collect at the laboratory.", self.code)

        messages.raise_event(
            EVENT_TEST_REPORT_PICKUP,
            self,
            f"test_report:{self.id}:pickup:{stage}",
            customer_text,
            subject=self.code,
            partners=self.recipient_id,
        )
        if not moment:
            return
        task_type = self.env[MODEL_TASK_TYPE].sudo().search([("trigger", "=", REPORT_POST_TRIGGER)], limit=1)
        messages.raise_event(
            EVENT_TEST_REPORT_PICKUP_EXPECTED,
            self,
            f"test_report:{self.id}:pickup_expected:{stage}",
            lambda env: (
                env._(
                    "Reminder: %(customer)s collects report %(report)s at the laboratory on %(time)s.",
                    customer=customer,
                    report=self.code,
                    time=notice_datetime(env, moment),
                )
                if reminder
                else env._(
                    "%(customer)s collects report %(report)s at the laboratory on %(time)s.",
                    customer=customer,
                    report=self.code,
                    time=notice_datetime(env, moment),
                )
            ),
            subject=self.code,
            partners=self._role_holders(task_type).user_id.partner_id,
        )

    @api.model
    def _pickup_reminder_domain(self):
        now = fields.Datetime.now()
        return (
            Domain("status", "=", "issued")
            & Domain("delivery_started_at", "!=", False)
            & Domain("pickup_reminded", "=", False)
            & Domain("pickup_at", ">", now)
            & Domain("pickup_at", "<=", now + timedelta(hours=PICKUP_REMINDER_HOURS))
        )

    def _remind_pickup(self):
        self.ensure_one()
        report = self.sudo()
        if report.status != "issued" or report.pickup_reminded or not report.pickup_at:
            return
        report._notify_pickup(reminder=True)
        report.write({"pickup_reminded": True})
