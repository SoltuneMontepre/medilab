from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_assistant.constants.limits import (
    DECISION_OWN_LIMIT,
    DECISION_RESET,
    EVENT_LIMIT_DECIDED,
    EVENT_LIMIT_REQUESTED,
    LIMIT_REQUEST_ACTION,
    LIMIT_REQUEST_TRIGGER,
    REQUEST_DECLINED,
    REQUEST_GRANTED,
    REQUEST_REQUESTED,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_LIMIT_REQUEST, MODEL_ASSISTANT_USAGE
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_MAIL_MESSAGE,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_RES_USERS,
    MODEL_TASK,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_assistant_limit_request as AssistantLimitRequestBase
else:
    AssistantLimitRequestBase = object

STATES = [(REQUEST_REQUESTED, "Requested"), (REQUEST_GRANTED, "Granted"), (REQUEST_DECLINED, "Declined")]
DECISIONS = [(DECISION_RESET, "Today's count started again"), (DECISION_OWN_LIMIT, "Own daily limit set")]
# The notification the panel listens to for a new reading of the person's use.
USAGE_NOTIFICATION = "sol_assistant.usage"


# Yêu Cầu Thêm Mức Dùng Trợ Lý
class AssistantLimitRequest(models.Model, AssistantLimitRequestBase):
    _name = MODEL_ASSISTANT_LIMIT_REQUEST
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Assistant Limit Request"
    _order = "id desc"
    _rec_name = "user_id"
    _permission_actions = ("read", "edit")

    _open_unique = models.UniqueIndex(
        "(user_id, day) WHERE state = 'requested'", "A person has one open request for more of the assistant a day."
    )

    if not TYPE_CHECKING:
        # The person who asks for more.
        user_id = fields.Many2one(
            MODEL_RES_USERS, string="Person", required=True, readonly=True, ondelete="restrict", index=True
        )
        # The company day the request is for.
        day = fields.Date(required=True, readonly=True, index=True)
        # The tokens the person had used that day when they asked.
        used_tokens = fields.Integer(string="Used", readonly=True)
        # The person's daily limit when they asked.
        limit_tokens = fields.Integer(string="Daily Limit", readonly=True)
        # Why the person needs more, in their words.
        reason = fields.Text(readonly=True)
        # Whether the request waits for an administrator, was granted or was declined.
        state = fields.Selection(
            STATES, string="Status", required=True, default=REQUEST_REQUESTED, readonly=True, index=True
        )
        # How the request was granted: today's count started again, or the person's own limit set.
        decision = fields.Selection(DECISIONS, readonly=True)
        # The person's own daily limit an administrator sets when granting the request that way.
        granted_limit = fields.Integer(string="New Daily Limit")
        # Why an administrator declined the request.
        decline_reason = fields.Text()
        # The administrator who decided.
        decided_by_id = fields.Many2one(MODEL_RES_USERS, string="Decided By", readonly=True, ondelete="set null")
        # When it was decided.
        decided_at = fields.Datetime(string="Decided At", readonly=True)

    @api.model
    def _request(self, reason):
        """The person's open request for more of today, or a new one, which administrators are notified of and given as
        a task."""
        today = limits.daily_limits(self.env)
        open_request = self.search(
            [("user_id", "=", self.env.uid), ("day", "=", today.day), ("state", "=", REQUEST_REQUESTED)], limit=1
        )
        if open_request:
            return open_request
        used, _laboratory = self.env[MODEL_ASSISTANT_USAGE]._used(today.day, self.env.uid)
        request = self.create(
            {
                "user_id": self.env.uid,
                "day": today.day,
                "used_tokens": used,
                "limit_tokens": today.person,
                "reason": (reason or "").strip() or False,
            }
        )
        request._create_task()
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_LIMIT_REQUESTED,
            request,
            f"assistant_limit:{request.id}:requested",
            lambda env, request=request: env._(
                "%(person)s reached their daily limit of the assistant and asks for more: %(reason)s",
                person=request.user_id.name,
                reason=request.reason or env._("no reason given"),
            ),
            subject=lambda env: env._("More of the assistant asked for"),
        )
        return request

    def _create_task(self):
        """Put each open request in the administrators' queue as a task, once; granting or declining it marks it
        done."""
        tasks = self.env[MODEL_TASK]
        for request in self.sudo().filtered(lambda item: item.state == REQUEST_REQUESTED):
            if not tasks._system_tasks_of(request, LIMIT_REQUEST_ACTION):
                tasks._create_for_event(LIMIT_REQUEST_TRIGGER, request, note=request.reason or False)

    def _values(self):
        """The request as the panel is given it."""
        self.ensure_one()
        return {
            "id": self.id,
            "state": self.state,
            "day": fields.Date.to_string(self.day),
            "reason": self.reason or "",
            "decision": self.decision or None,
            "decline_reason": self.decline_reason or "",
        }

    def _open(self):
        """The request, checked to be one the user may decide and still open."""
        self.ensure_one()
        self._check_permission("edit")
        if self.state != REQUEST_REQUESTED:
            raise UserError(self.env._("This request was already decided."))
        return self

    def _decide(self, values):
        """Write the decision, mark its task done, notify the person and give their panel a new reading of their use."""
        self.write({**values, "decided_by_id": self.env.uid, "decided_at": fields.Datetime.now()})
        self.env[MODEL_TASK]._close_for_document(self, LIMIT_REQUEST_ACTION)
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_LIMIT_DECIDED,
            self,
            f"assistant_limit:{self.id}:decided",
            self._decided_body,
            subject=lambda env: env._("Your request for more of the assistant"),
            partners=self.user_id.partner_id,
        )
        person_env = self.env(user=self.user_id)
        self.user_id._bus_send(USAGE_NOTIFICATION, limits.usage(person_env))

    def _decided_body(self, env):
        request = self.with_env(env)
        if request.state == REQUEST_DECLINED:
            return env._("An administrator declined your request for more of the assistant: %s", request.decline_reason)
        if request.decision == DECISION_OWN_LIMIT:
            return env._(
                "An administrator granted your request: your daily limit of the assistant is now %s tokens.",
                request.granted_limit,
            )
        return env._("An administrator granted your request: your count of the assistant for today starts again.")

    def action_grant_reset(self):
        """Grant the request by starting the person's count of the day again."""
        request = self._open()
        self.env[MODEL_ASSISTANT_USAGE].sudo()._grant(request.user_id.id, request.day)
        request._decide({"state": REQUEST_GRANTED, "decision": DECISION_RESET})
        request._audit("approve", self.env._("Today's count of the assistant started again."))

    def action_grant_limit(self):
        """Grant the request by setting the person's own daily limit to the figure of the request."""
        request = self._open()
        if request.granted_limit <= request.used_tokens:
            raise UserError(self.env._("Set a new daily limit above what the person used today."))
        # sudo: the person's own limit is a field of administrators, and deciding the request is the right to set it.
        person = self.env[MODEL_PERSON].sudo().search([("user_id", "=", request.user_id.id)], limit=1)
        if not person:
            raise UserError(self.env._("%s has no person, so no own limit can be set.", request.user_id.name))
        person.write({"assistant_own_limit": True, "assistant_daily_tokens": request.granted_limit})
        request._decide({"state": REQUEST_GRANTED, "decision": DECISION_OWN_LIMIT})
        request._audit("approve", self.env._("Own daily limit set to %s tokens.", request.granted_limit))

    def action_decline(self):
        """Decline the request, with the reason the person is told."""
        request = self._open()
        if not (request.decline_reason or "").strip():
            raise UserError(self.env._("Write why the request is declined."))
        request._decide({"state": REQUEST_DECLINED})
        request._audit("reject", request.decline_reason)
