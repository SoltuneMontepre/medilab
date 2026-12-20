from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MAIL_MESSAGE,
    MODEL_MAIL_MESSAGE_SUBTYPE,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_RESULT_REJECTED, EVENT_TEST_RESULT_SENT
from odoo.addons.sol_laboratory.models.sample_collection.subcontract_dispatch import SENT_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultNotificationBase
else:
    TestResultNotificationBase = object


# Kết Quả Thử Nghiệm: the head of the department that tested a result is told when it is sent for approval, and a
# notice about the result opens its dispatch in the subcontractor's portal.
class TestResultNotification(models.Model, TestResultNotificationBase):
    _inherit = MODEL_TEST_RESULT

    def _approval_set_state(self, state):
        sent = self.status == STATE_NONE and state == STATE_REQUESTED
        return_value = super()._approval_set_state(state)
        if sent:
            self._notify_sent()
        return return_value

    def _notify_sent(self):
        """Tell the head of the department that tested the result, unless the head sent it. A result sent again after
        its tester withdrew it is told again, once for each version of the document."""
        self.ensure_one()
        result = self.sudo()
        heads = result._approval_department().manager_id.user_id.partner_id - self.env.user.partner_id
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TEST_RESULT_SENT,
            result,
            f"test_result:{result.id}:{result.document_version}:sent",
            *result._notice_texts("sent"),
            partners=heads,
        )

    def _notify_sent_back(self, approvals, reason):
        """Tell the head of the department that tested the result why it waits for their approval again, once for each
        rejection of its report, which withdrew the approvals."""
        self.ensure_one()
        result = self.sudo()

        def reference(env):
            return result.with_context(lang=env.lang)._email_reference()

        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_TEST_RESULT_SENT,
            result,
            f"test_result:{result.id}:{max(approvals.ids, default=0)}:sent_back",
            lambda env: env._(
                "Result %(result)s waits for your approval again, as the lab head rejected its report: %(reason)s",
                result=reference(env),
                reason=reason,
            ),
            reference,
            partners=result._approval_department().manager_id.user_id.partner_id - self.env.user.partner_id,
        )

    def _notice_texts(self, kind, reason=None):
        """The text and subject of the notice that the result was sent or rejected, as functions of the environment
        that writes them, so each reader reads the parameter in their language. A rejection gives its reason."""
        self.ensure_one()
        result = self.sudo()

        def reference(env):
            return result.with_context(lang=env.lang)._email_reference()

        if kind == "rejected":
            given = reason if reason is not None else result._approval_rejection_reason()
            event = self.env[MODEL_MAIL_MESSAGE_SUBTYPE]._event(EVENT_TEST_RESULT_REJECTED)

            def rejected_subject(env):
                title = event.with_env(env).name if event else env._("Test result rejected")
                return f"{title} – {reference(env)}"

            return (
                lambda env: env._("Result %(result)s was rejected: %(reason)s", result=reference(env), reason=given),
                rejected_subject,
            )
        return lambda env: env._("Result %s was sent for approval.", reference(env)), reference

    def _portal_notice_url(self):
        """A notice about a result, such as its rejection, opens the page of the latest dispatch its test was sent in, in
        the subcontractor's portal; None for a result tested in the laboratory."""
        self.ensure_one()
        sent = self.sample_test_id.dispatch_ids.filtered(lambda dispatch: dispatch.status in SENT_STATUSES)
        dispatch = sent.sorted("id")[-1:]
        return dispatch._portal_notice_url() if dispatch else None
