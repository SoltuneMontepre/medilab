from datetime import date
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_MAIL_MESSAGE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_DISPATCH_DELIVERY_FAILED,
    EVENT_DISPATCH_RECEIVED,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchBase
else:
    SubcontractDispatchBase = object


# Phiếu Gửi Thầu Phụ: carrying it to the subcontractor and its receipt there.
class SubcontractDispatchDelivery(models.Model, SubcontractDispatchBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    if not TYPE_CHECKING:
        # Why the dispatch cannot be sent now, such as no carrier entered yet; empty when it can be sent.
        send_refusal = fields.Char(compute="_compute_send_refusal")
        # True when the draft dispatch can be sent now: its sample tests, subcontractor, carrier and expected date allow
        # it.
        can_send = fields.Boolean(compute="_compute_send_refusal")
        # True when the current user may take the draft dispatch to the subcontractor: its sample delivery staff, once
        # nothing but the carrier stops it being sent.
        can_hand_over = fields.Boolean(compute="_compute_carrier_actions")
        # True when the current user may record that the delivery of the sent dispatch failed: its sample delivery
        # staff, or a person who edits dispatches.
        can_report_failure = fields.Boolean(compute="_compute_carrier_actions")
        # True when the subcontractor's default contact person is archived, which stops the dispatch being sent.
        contact_person_archived = fields.Boolean(compute="_compute_contact_person_archived")

    @api.depends_context("uid")
    @api.depends(
        "status",
        "courier_id",
        "subcontractor_id",
        "sample_test_ids",
        "sent_date",
        "expected_date",
        "sample_test_ids.parameter_method_id.turnaround_days",
    )
    def _compute_carrier_actions(self):
        editor = self._has_permission("edit")
        for dispatch in self:
            dispatch.can_hand_over = (
                dispatch.status == "draft" and dispatch.carried_by_me and not dispatch._send_refusal(carrier=False)
            )
            dispatch.can_report_failure = dispatch.status == "sent" and (editor or dispatch.carried_by_me)

    @api.depends(
        "status",
        "code",
        "subcontractor_id",
        "sample_test_ids",
        "courier_id",
        "delivery_service",
        "tracking_number",
        "sent_date",
        "expected_date",
        "sample_test_ids.parameter_method_id.turnaround_days",
    )
    def _compute_send_refusal(self):
        for dispatch in self:
            # A new dispatch is sent once it is saved with its code.
            saved = dispatch.status == "draft" and bool(dispatch.code)
            dispatch.send_refusal = (saved and dispatch._send_refusal()) or False
            dispatch.can_send = saved and not dispatch.send_refusal

    @api.depends("subcontractor_id")
    def _compute_contact_person_archived(self):
        for dispatch in self:
            contact = dispatch.sudo().subcontractor_id.contact_person_id
            dispatch.contact_person_archived = bool(contact) and not contact.active

    def _turnaround_date(self, sent_date: date) -> date | None:
        """The sent date plus the longest turnaround of the dispatch's ways of testing; None when none has one."""
        self.ensure_one()
        days = [day or 0 for day in self.sudo().sample_test_ids.parameter_method_id.mapped("turnaround_days")]
        return self.env[MODEL_TEST_REQUEST]._date_after_working_days(sent_date, max(days)) if any(days) else None

    def _send_refusal(self, carrier=True) -> str:
        """Why the dispatch cannot be sent now; empty when it can. Without the carrier, what the sample delivery staff
        enter when they hand it over is not checked."""
        self.ensure_one()
        # With full rights: sample delivery staff see what stops the dispatch they carry.
        dispatch = self.sudo()
        code = dispatch.code
        if dispatch.status != "draft":
            return self.env._("Only a draft dispatch can be sent: %s", code)
        if not dispatch.sample_test_ids:
            return self.env._("Add the sample tests to %s before sending it.", code)
        if not dispatch.subcontractor_id._can_be_chosen():
            return self.env._("%s cannot be chosen: it is archived.", dispatch.subcontractor_id.display_name)
        if dispatch.contact_person_archived:
            return self.env._(
                "The default contact person of %(subcontractor)s is archived. Choose another before sending "
                "%(dispatch)s.",
                subcontractor=dispatch.subcontractor_id.display_name,
                dispatch=code,
            )
        if carrier and not dispatch.courier_id and not dispatch.delivery_service:
            return self.env._("Enter the sample delivery staff or the delivery service taking %s.", code)
        if carrier and dispatch.delivery_service and not dispatch.tracking_number:
            return self.env._("Enter the tracking number the delivery service gave %s.", code)
        sent_date = dispatch.sent_date or fields.Date.context_today(self)
        expected_date = dispatch.expected_date or dispatch._turnaround_date(sent_date)
        if not expected_date or expected_date < sent_date:
            return self.env._("Enter when the results of %s are expected back, not before it is sent.", code)
        return ""

    def _hand_over(self, delivery_service: str | bool = False, tracking_number: str | bool = False):
        """The dispatch's sample delivery staff take it, or hand it to a delivery service with its tracking number;
        it is sent from then on."""
        self.ensure_one()
        if self.status != "draft" or not self.carried_by_me:
            raise UserError(self.env._("Only the sample delivery staff taking %s can hand it over.", self.code))
        if refusal := self._send_refusal(carrier=False):
            raise UserError(refusal)
        dispatch = self.sudo()
        dispatch.write({"delivery_service": delivery_service or False, "tracking_number": tracking_number or False})
        dispatch.action_send()

    def _report_failed_delivery(self, reason):
        """The delivery of the sent dispatch failed: it is cancelled with the reason and its tests stay outsourced, so
        the heads of their departments ask for the samples again and put them in a new dispatch."""
        self.ensure_one()
        if not (reason or "").strip():
            raise UserError(self.env._("Give the reason the delivery failed."))
        if not self.can_report_failure:
            raise UserError(
                self.env._(
                    "Only the sample delivery staff carrying %s, or a person who edits dispatches, can record that its "
                    "delivery failed.",
                    self.code,
                )
            )
        dispatch = self.sudo()
        if dispatch.sample_test_ids.result_ids:
            raise UserError(self.env._("A dispatch whose sample tests have results cannot be cancelled."))
        dispatch.write({"status": "cancelled", "failure_reason": reason.strip()})
        dispatch._notify_heads(
            EVENT_DISPATCH_DELIVERY_FAILED,
            "delivery_failed",
            lambda env: env._(
                "The delivery of %(dispatch)s to %(subcontractor)s failed: %(reason)s Its sample tests stay outsourced; "
                "ask for the samples again and put them in a new dispatch.",
                dispatch=dispatch.code,
                subcontractor=dispatch.subcontractor_id.name,
                reason=reason.strip(),
            ),
        )

    def _portal_confirm_receipt(self):
        """The subcontractor's person confirms the samples of the sent dispatch arrived; the heads are told."""
        self.ensure_one()
        if self.status != "sent":
            raise UserError(self.env._("Only a sent dispatch can be received."))
        dispatch = self.sudo()
        dispatch.write({"status": "received", "received_date": fields.Date.context_today(self)})
        dispatch._notify_heads(
            EVENT_DISPATCH_RECEIVED,
            "received",
            lambda env: env._(
                "%(subcontractor)s confirmed receipt of %(dispatch)s; it can enter the results.",
                subcontractor=dispatch.subcontractor_id.name,
                dispatch=dispatch.code,
            ),
        )

    def _heads(self):
        """The users who head the departments that test the dispatch's sample tests."""
        departments = self.env[MODEL_DEPARTMENT].union(
            test._testing_department() for test in self.sudo().sample_test_ids
        )
        return departments.manager_id.user_id.partner_id - self.env.user.partner_id

    def _notify_heads(self, event, kind, body):
        self.ensure_one()
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            event, self, f"subcontract_dispatch:{self.id}:{kind}", body, subject=self.code, partners=self._heads()
        )
