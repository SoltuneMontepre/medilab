import math
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.approvals import STATE_REJECTED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_CODE_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_ROLE,
    MODEL_SAMPLE_TEST,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_SUBCONTRACTOR,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.portal import DISPATCHES_PAGE
from odoo.addons.sol_laboratory.constants.settings import SAMPLE_DELIVERY_ROLE_PARAMETER
from odoo.addons.sol_laboratory.constants.xml_ids import DISPATCH_READER_GROUP
from odoo.addons.sol_laboratory.services.number_text import plain_digits

if TYPE_CHECKING:
    from datetime import date

    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchBase
else:
    SubcontractDispatchBase = object

# What goes to whom; fixed once the dispatch is sent.
CONTENT_FIELDS = frozenset({"subcontractor_id", "sample_test_ids"})
# The subcontractor's report, attached once the dispatch is sent.
REPORT_FIELDS = frozenset({"report_file", "report_filename"})
# The statuses of a dispatch whose samples have left the laboratory.
SENT_STATUSES = ("sent", "received")


# Phiếu Gửi Thầu Phụ
class SubcontractDispatch(models.Model, SubcontractDispatchBase):
    _name = MODEL_SUBCONTRACT_DISPATCH
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_CODE_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Subcontract Dispatch"
    _order = "id desc"
    _rec_name = "code"
    # A dispatch is cancelled, never archived or deleted.
    _permission_actions = ("read", "create", "edit")

    if not TYPE_CHECKING:
        # Unique code of the dispatch, such as PGTP.2026.0001; filled from a sequence when left empty.
        code = fields.Char(required=True, copy=False, readonly=True)
        # The subcontractor the tests are sent to.
        subcontractor_id = fields.Many2one(MODEL_SUBCONTRACTOR, required=True, ondelete="restrict", index=True)
        # Date the samples were sent.
        sent_date = fields.Date(copy=False)
        # Sample delivery staff who take the samples, also when they hand them to a delivery service.
        courier_id = fields.Many2one(MODEL_PERSON, string="Sample Delivery Staff", ondelete="restrict")
        # Delivery service that carries the samples to the subcontractor; empty when sample delivery staff do.
        delivery_service = fields.Char()
        # Tracking number the delivery service gave the samples.
        tracking_number = fields.Char()
        # Date the results are expected back: the date sent plus the longest turnaround of its ways of testing, unless
        # entered.
        expected_date = fields.Date(index=True)
        # Why the delivery to the subcontractor failed, recorded when it cancelled the sent dispatch.
        failure_reason = fields.Text(readonly=True, copy=False)
        # Date the results came back.
        received_date = fields.Date(copy=False)
        # Where the dispatch is: draft, sent, received or cancelled.
        status = fields.Selection(
            [("draft", "Draft"), ("sent", "Sent"), ("received", "Received"), ("cancelled", "Cancelled")],
            required=True,
            default="draft",
            readonly=True,
            copy=False,
        )
        # Free notes about the dispatch.
        note = fields.Text()
        # The report the subcontractor returned with the results.
        report_file = fields.Binary(
            string="Subcontractor's Report", attachment=True, copy=False, groups=DISPATCH_READER_GROUP
        )
        # File name of the subcontractor's report.
        report_filename = fields.Char(copy=False, groups=DISPATCH_READER_GROUP)
        # Sample tests in the dispatch.
        sample_test_ids = fields.Many2many(
            MODEL_SAMPLE_TEST,
            "medilab_subcontract_dispatch_test_rel",
            "dispatch_id",
            "sample_test_id",
            string="Sample Tests",
            ondelete="restrict",
        )
        # People who can take the dispatch: those holding the sample delivery staff role named in the settings.
        courier_choice_ids = fields.Many2many(
            MODEL_PERSON,
            string="Sample Delivery Staff to Choose",
            compute="_compute_courier_choice_ids",
            compute_sudo=True,
        )
        # True when the current user is the sample delivery staff taking the dispatch.
        carried_by_me = fields.Boolean(compute="_compute_carried_by_me", search="_search_carried_by_me")

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a dispatch must be unique.")

    def _compute_courier_choice_ids(self):
        couriers = self._sample_delivery_staff()
        for dispatch in self:
            dispatch.courier_choice_ids = couriers

    @api.model
    def _sample_delivery_staff(self):
        # With full rights: only administrators read who holds a role.
        role_id = self.env["ir.config_parameter"].sudo().get_int(SAMPLE_DELIVERY_ROLE_PARAMETER)
        people = self.env[MODEL_ROLE].sudo().browse(role_id).exists().person_ids
        return self.env[MODEL_PERSON].browse(people.ids)

    @api.depends_context("uid")
    @api.depends("courier_id")
    def _compute_carried_by_me(self):
        person = self.env[MODEL_PERSON]._current()
        for dispatch in self:
            dispatch.carried_by_me = bool(person) and dispatch.courier_id == person

    def _search_carried_by_me(self, operator, value):
        # By the person's id: sample delivery staff need not read people to see what they carry.
        if operator != "in" or True not in value:
            return NotImplemented
        person = self.env[MODEL_PERSON]._current()
        return Domain("courier_id", "=", person.id) if person else Domain.FALSE

    @api.constrains("subcontractor_id")
    def _check_subcontractor(self):
        for dispatch in self:
            if not dispatch.subcontractor_id._can_be_chosen():
                raise ValidationError(
                    self.env._(
                        "%s cannot be chosen: it is archived.",
                        dispatch.subcontractor_id.display_name,
                    )
                )

    @api.constrains("courier_id")
    def _check_courier(self):
        couriers = self._sample_delivery_staff()
        for dispatch in self:
            if dispatch.courier_id and dispatch.courier_id not in couriers:
                raise ValidationError(
                    self.env._(
                        "%s does not hold the sample delivery staff role named in the Laboratory settings.",
                        dispatch.courier_id.sudo().name,
                    )
                )

    @api.constrains("subcontractor_id", "sample_test_ids")
    def _check_sample_tests(self):
        for dispatch in self.sudo():
            for test in dispatch.sample_test_ids:
                if test.status != "outsourced" or test.subcontractor_id != dispatch.subcontractor_id:
                    raise ValidationError(
                        self.env._(
                            "%(test)s is not outsourced to %(subcontractor)s.",
                            test=test.display_name,
                            subcontractor=dispatch.subcontractor_id.display_name,
                        )
                    )
            if dispatch.search_count(
                [
                    ("id", "!=", dispatch.id),
                    ("status", "!=", "cancelled"),
                    ("sample_test_ids", "in", dispatch.sample_test_ids.ids),
                ],
                limit=1,
            ):
                raise ValidationError(self.env._("A sample test of %s is already in another dispatch.", dispatch.code))

    @api.model_create_multi
    def create(self, vals_list):
        # A dispatch starts as a draft; only its buttons move it on.
        if not self.env.su:
            for vals in vals_list:
                vals.pop("status", None)
        return super().create(vals_list)

    def write(self, vals):
        if "status" in vals and not self.env.su:
            raise UserError(self.env._("Send, receive or cancel a dispatch with its buttons."))
        if CONTENT_FIELDS & set(vals) and any(dispatch.status != "draft" for dispatch in self):
            raise UserError(self.env._("Only a draft dispatch can change its subcontractor or sample tests."))
        if REPORT_FIELDS & set(vals):
            if any(dispatch.status not in SENT_STATUSES for dispatch in self):
                raise UserError(self.env._("Attach the subcontractor's report to a sent or received dispatch."))
            if "report_file" in vals and not vals["report_file"]:
                raise UserError(self.env._("The subcontractor's report is kept; attach another file to replace it."))
        return super().write(vals)

    def action_send(self):
        today = fields.Date.context_today(self)
        for dispatch in self:
            if dispatch.status != "draft":
                raise UserError(self.env._("Only a draft dispatch can be sent: %s", dispatch.code))
            if not dispatch.sample_test_ids:
                raise UserError(self.env._("Add the sample tests to %s before sending it.", dispatch.code))
            dispatch._check_subcontractor()
            dispatch._check_contact_person()
            dispatch._check_carrier()
            sent_date: date = dispatch.sent_date or today
            expected_date = dispatch.expected_date or dispatch._turnaround_date(sent_date)
            if not expected_date or expected_date < sent_date:
                raise UserError(
                    self.env._("Enter when the results of %s are expected back, not before it is sent.", dispatch.code)
                )
            dispatch._set_status("sent", sent_date=sent_date, expected_date=expected_date)
            dispatch._notify_sent()

    def _check_carrier(self):
        """The dispatch is carried by its sample delivery staff or a delivery service, which gives a tracking number."""
        self.ensure_one()
        if not self.courier_id and not self.delivery_service:
            raise UserError(self.env._("Enter the sample delivery staff or the delivery service taking %s.", self.code))
        if self.delivery_service and not self.tracking_number:
            raise UserError(self.env._("Enter the tracking number the delivery service gave %s.", self.code))

    def action_receive(self):
        if any(dispatch.status != "sent" for dispatch in self):
            raise UserError(self.env._("Only a sent dispatch can be received."))
        self._set_status("received", received_date=fields.Date.context_today(self))

    def action_cancel(self):
        if any(dispatch.status not in ("draft", "sent") for dispatch in self):
            raise UserError(self.env._("Only a draft or sent dispatch can be cancelled."))
        if self.sudo().sample_test_ids.result_ids:
            raise UserError(self.env._("A dispatch whose sample tests have results cannot be cancelled."))
        self._set_status("cancelled")

    def _set_status(self, status, **vals):
        self._check_permission("edit")
        self.sudo().write({"status": status, **vals})

    def _portal_notice_url(self):
        """A notice about a dispatch opens its page in the subcontractor's portal."""
        self.ensure_one()
        return f"{DISPATCHES_PAGE}/{self.id}"

    @api.model
    def _portal_subcontractors(self, user):
        """The subcontractors the portal user works for."""
        return user.partner_id.commercial_partner_id.sudo().subcontractor_ids

    @api.model
    def _portal_domain(self, user, status=None):
        """The sent and received dispatches of the subcontractor the portal user works for, or those of one status."""
        statuses = [status] if status in SENT_STATUSES else SENT_STATUSES
        return Domain("subcontractor_id", "in", self._portal_subcontractors(user).ids) & Domain(
            "status", "in", statuses
        )

    @api.model
    def _portal_dispatches(self, user, dispatch_id=None, status=None):
        # Read with full rights: the portal pages show them without the customer.
        domain = self._portal_domain(user, status)
        return self.with_user(user).sudo().search(domain & Domain("id", "=", dispatch_id) if dispatch_id else domain)

    def _portal_enter_result(self, sample_test_id, value, value_text):
        """A subcontractor's person enters the result of a test of the dispatch, as a number or as a text; it goes
        straight to the head of department for approval."""
        self.ensure_one()
        test = self._portal_open_test(sample_test_id)
        text = (value_text or "").strip()
        number = (value or "").strip().replace(",", ".")
        if not text and not number:
            raise UserError(self.env._("Enter the result as a number or as a text."))
        vals: dict[str, object] = {"sample_test_id": test.id, "value_text": text or False}
        if not text:
            vals.update(self._portal_number_values(test, number, value))
        result = self.env[MODEL_TEST_RESULT].sudo().create(vals)
        result._send_from_portal()
        return result

    def _portal_open_test(self, sample_test_id):
        """The outsourced test of the received dispatch that still takes the subcontractor's result."""
        test = self.sample_test_ids.filtered(lambda other: other.id == sample_test_id)
        if self.status != "received":
            raise UserError(self.env._("Confirm receipt of %s before entering its results.", self.code))
        if not test or test.status not in ("outsourced", "result_entered", "approved") or not test.subcontractor_id:
            raise UserError(self.env._("A result is entered only for an outsourced test of this dispatch."))
        if test.status != "outsourced" or test.result_ids.filtered(
            lambda result: result.is_reported and result.status != STATE_REJECTED
        ):
            raise UserError(self.env._("The result of %s is already entered.", test.display_name))
        return test

    def _portal_number_values(self, test, number, typed):
        """The value of a number the subcontractor typed, with its decimals when they are more than the way shows."""
        try:
            measured = float(number)
        except ValueError:
            measured = math.nan
        if not math.isfinite(measured):
            raise UserError(self.env._("%s is not a number.", typed))
        vals: dict[str, object] = {"value": measured}
        decimals = len(number.split(".")[1]) if "." in number and "e" not in number.lower() else plain_digits(measured)
        if decimals > test.parameter_method_id._applicability(test.sample_id.sample_type_id).result_decimals:
            vals["value_decimals"] = min(15, decimals)
        return vals
