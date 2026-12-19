from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_CODE_MIXIN,
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_IR_ATTACHMENT,
    MODEL_LABORATORY_DEVICE,
    MODEL_LOCK_MIXIN,
    MODEL_PERMISSION_MIXIN,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_HANDOVER_RECORD_SIGNED
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT
from odoo.addons.sol_laboratory.services.notice_text import notice_datetime
from odoo.addons.sol_laboratory.services.signing_browser import request_browser
from odoo.addons.sol_laboratory.services.signing_confirmation import SigningConfirmationRequired

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record as HandoverRecordBase
else:
    HandoverRecordBase = object

# Fields only signing sets, so a record is signed only with the customer's signature, its PDF and its email.
SIGNING_FIELDS = frozenset(
    {
        "status",
        "signed_at",
        "signature_attachment_id",
        "staff_signature_attachment_id",
        "signed_device_id",
        "signed_browser",
        "attachment_id",
        "sent_at",
    }
)


# Biên Bản Giao Nhận Mẫu
class HandoverRecord(models.Model, HandoverRecordBase):
    _name = MODEL_HANDOVER_RECORD
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_CODE_MIXIN, MODEL_AUDIT_MIXIN]
    _audit_children = ("sample_ids",)
    _description = "Handover Record"
    _order = "handed_over_at desc, id desc"
    _rec_name = "code"
    # A signed record is never edited or deleted; a correction is a new record.
    _permission_actions = ("read", "create", "edit")
    _lock_free_buttons = ("action_download",)
    # The Medilab Mobile screen that opens it.
    _mobile_screen = "handover_record"

    if not TYPE_CHECKING:
        # Unique code of the record, such as BBGN.2026.0001; filled from a sequence when left empty.
        code = fields.Char(required=True, copy=False, readonly=True)
        # The test request whose samples are handed over.
        request_id = fields.Many2one(
            MODEL_TEST_REQUEST, string="Test Request", required=True, ondelete="restrict", index=True
        )
        # When the samples were handed over.
        handed_over_at = fields.Datetime(required=True, default=fields.Datetime.now)
        # Name of the customer's person who handed the samples over and signed.
        handed_over_by_name = fields.Char(string="Handed Over By", required=True)
        # Sample delivery staff who took the samples; the person filling in the record by default.
        received_by_id = fields.Many2one(
            MODEL_PERSON,
            string="Received By",
            required=True,
            ondelete="restrict",
            default=lambda self: self.env[MODEL_PERSON]._current(),
        )
        # Whether the customer has signed: draft or signed.
        status = fields.Selection(
            [("draft", "Draft"), ("signed", "Signed")], required=True, default="draft", readonly=True, copy=False
        )
        # When the customer signed.
        signed_at = fields.Datetime(readonly=True, copy=False)
        # Image of the customer's handwritten signature.
        signature_attachment_id = fields.Many2one(
            MODEL_IR_ATTACHMENT, string="Signature Attachment", readonly=True, copy=False, ondelete="restrict"
        )
        # Copy of the signature image of the staff member who took the samples, when the customer signed.
        staff_signature_attachment_id = fields.Many2one(
            MODEL_IR_ATTACHMENT, string="Staff Signature Attachment", readonly=True, copy=False, ondelete="restrict"
        )
        # The customer's signature image, as the form shows it.
        signature_image = fields.Binary(string="Signature", compute="_compute_signature_images")
        # The staff member's signature image, as the form shows it.
        staff_signature_image = fields.Binary(string="Staff Signature", compute="_compute_signature_images")
        # The signed-in phone the customer signed on; a phone is never deleted.
        signed_device_id = fields.Many2one(
            MODEL_LABORATORY_DEVICE, string="Signed on Device", readonly=True, copy=False, ondelete="restrict"
        )
        # The browser the customer signed in on the web, with its platform; empty when signed on a phone.
        signed_browser = fields.Char(string="Signed in Browser", readonly=True, copy=False)
        # The record's PDF.
        attachment_id = fields.Many2one(
            MODEL_IR_ATTACHMENT, string="PDF", readonly=True, copy=False, ondelete="restrict"
        )
        # When the PDF was emailed to the customer.
        sent_at = fields.Datetime(readonly=True, copy=False)
        # Samples on the record, with the physical samples, packaging and condition handed over.
        sample_ids = fields.One2many(MODEL_HANDOVER_RECORD_SAMPLE, "record_id", string="Samples")
        # Why the customer may not sign the record yet, such as its test request being a draft; empty once they may.
        signing_notice = fields.Char(compute="_compute_signing_notice", compute_sudo=True)
        # Why a draft lists none of its request's samples: other drafts of the request already list them.
        other_draft_notice = fields.Char(compute="_compute_other_draft_notice")

    _code_unique = models.Constraint("UNIQUE(code)", "The code of a handover record must be unique.")

    @api.depends("request_id.status")
    def _compute_signing_notice(self):
        for record in self:
            request = record.request_id
            record.signing_notice = request.status == "draft" and self.env._(
                "Handover record %s is signed once test request %s is confirmed.", record.code, request.code
            )

    @api.depends("request_id", "sample_ids", "status")
    def _compute_other_draft_notice(self):
        for record in self:
            others = self.browse()
            if record.status == "draft" and record.request_id and not record.sample_ids:
                others = self.search(
                    [
                        ("request_id", "=", record.request_id.id),
                        ("status", "=", "draft"),
                        ("id", "!=", record._origin.id or 0),
                        ("sample_ids", "!=", False),
                    ]
                )
            record.other_draft_notice = bool(others) and self.env._(
                "%(records)s, a draft of %(request)s, already lists its samples still to hand over: record them there.",
                records=format_list(self.env, others.mapped("code")),
                request=record.request_id.code,
            )

    def _check_signing_allowed(self):
        for record in self:
            if record.signing_notice:
                raise UserError(record.signing_notice)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            for vals in vals_list:
                for name in SIGNING_FIELDS:
                    vals.pop(name, None)
        records = super().create(vals_list)
        records._check_lists_samples()
        return records

    def write(self, vals):
        if any(record.status == "signed" for record in self):
            raise UserError(self.env._("A signed handover record cannot be changed. Create a new record instead."))
        if SIGNING_FIELDS & set(vals) and not self.env.su:
            raise UserError(self.env._("A handover record is signed only by having the customer sign it."))
        result = super().write(vals)
        if "sample_ids" in vals:
            self._check_lists_samples()
        return result

    def _check_lists_samples(self):
        """Refuse a record that lists no sample: it has nothing for the customer to sign. A record started by hand whose
        samples another draft lists names that draft, where staff record them."""
        for record in self.filtered(lambda record: not record.sample_ids):
            raise UserError(
                record.other_draft_notice
                or self.env._("Add the samples handed over to the handover record before saving it.")
            )

    @api.model
    def _default_handed_over_by(self, request):
        request = request.sudo()
        contact = request.report_recipient_id or request.customer_id.partner_id
        return contact.name or request.customer_id.display_name or False

    @api.model
    def _sample_line_vals(self, sample):
        """Values for a handover record line, pre-filling receipt details when the sample was already received and no
        signed record handed any of it over yet; a later handover starts from what is still missing."""
        vals = {"sample_id": sample.id}
        if sample._signed_handover_lines():
            return vals
        if sample.received_count:
            vals["actual_count"] = sample.received_count
        if sample.physical_state:
            vals["physical_state"] = sample.physical_state
        if sample.packaging_type_id:
            vals["packaging_type_id"] = sample.packaging_type_id.id
        if sample.condition:
            vals["condition"] = sample.condition
        if sample.condition_note:
            vals["condition_note"] = sample.condition_note
        return vals

    # Lists the request's samples still to be handed over, so staff only fill in what they received. A sample a signed
    # record handed over short stays listed for the next collection, even once received.
    @api.onchange("request_id")
    def _onchange_request_id(self):
        if self.request_id:
            if not self.handed_over_by_name:
                self.handed_over_by_name = self._default_handed_over_by(self.request_id)
            if not self.received_by_id:
                self.received_by_id = self.env[MODEL_PERSON]._current()
        samples = self.request_id.sample_ids.filtered(lambda sample: sample._awaits_handover(self))
        self.sample_ids = [Command.clear()] + [Command.create(self._sample_line_vals(sample)) for sample in samples]

    @api.model
    def _ensure_counter_handover(self, request, samples, receiver=None):
        """Ensure a draft handover record lists counter-received unsigned samples, pre-filled with their receipt
        details so staff can immediately have the customer sign it. A sample another draft already lists is updated
        there; the others go on the receiver's own draft."""
        if not samples:
            return self.browse()
        drafts = self.search([("request_id", "=", request.id), ("status", "=", "draft")], order="id desc")
        listed = {line.sample_id.id: line for line in drafts.sample_ids}
        for sample in samples.filtered(lambda sample: sample.id in listed):
            listed[sample.id]._fill_receipt(self._sample_line_vals(sample))
        unlisted = samples.filtered(lambda sample: sample.id not in listed)
        if not unlisted:
            return drafts.filtered(lambda draft: draft.sample_ids.sample_id & samples)
        person = receiver or self.env[MODEL_PERSON]._current()
        if not person:
            return self.browse()
        lines = [Command.create(self._sample_line_vals(sample)) for sample in unlisted]
        draft = drafts.filtered(lambda draft: draft.received_by_id == person)[:1]
        if draft:
            draft.write({"sample_ids": lines})
            return draft
        return self.create(
            {
                "request_id": request.id,
                "handed_over_by_name": self._default_handed_over_by(request) or request.code,
                "received_by_id": person.id,
                "sample_ids": lines,
            }
        )

    def _list_samples(self, samples):
        """Add a line for each of the samples the draft record does not list yet, for staff to record at the
        customer's site."""
        self.ensure_one()
        unlisted = samples - self.sample_ids.sample_id
        if unlisted:
            self.write({"sample_ids": [Command.create({"sample_id": sample.id}) for sample in unlisted]})

    @api.depends("signature_attachment_id", "staff_signature_attachment_id")
    def _compute_signature_images(self):
        for record in self:
            record.signature_image = record.signature_attachment_id.raw or False
            record.staff_signature_image = record.staff_signature_attachment_id.raw or False

    @api.ondelete(at_uninstall=False)
    def _unlink_except_signed_records(self):
        if any(record.status == "signed" for record in self):
            raise UserError(self.env._("A signed handover record cannot be deleted."))

    def action_sign(self, signature, preview_token):
        """Record the customer's handwritten signature, as PNG bytes, on the record shown to them as its PDF with the
        preview token, with the browser of the request it was signed in."""
        browser = request_browser()
        for record in self:
            record._check_shown(preview_token)
            record._sign(signature, browser=browser)

    def action_download(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}?download=true",
            "target": "self",
        }

    def _check_staff_may_sign(self):
        """Refuse having the customer sign unless the person is the staff member who took the samples, with a signature
        image, a signing authenticator and an open signing window."""
        self.ensure_one()
        person = self._check_staff_ready()
        if not person._signing_window_open():
            raise SigningConfirmationRequired(
                self.env._("Enter a code of your signing authenticator before the customer signs.")
            )
        return person

    def _email_facts(self):
        """The record number, its test request and when the samples were handed over, as a customer's email sums them
        up."""
        self.ensure_one()
        return [
            (self.env._("Record number"), self.code),
            (self.env._("Test request"), self.request_id.code),
            (self.env._("Handed over at"), notice_datetime(self.env, self.handed_over_at)),
        ]

    def _sign(self, signature, device=None, browser: str | bool = False):
        self.ensure_one()
        if self.status != "draft":
            raise UserError(self.env._("A signed handover record cannot be changed. Create a new record instead."))
        recorded = self.sample_ids.filtered("condition")
        if not recorded:
            raise UserError(self.env._("Add the samples to handover record %s before signing it.", self.code))
        for line in recorded.filtered(lambda line: not line.packaging_type_id):
            raise UserError(self.env._("Choose the packaging of %s handed over before signing.", line.sample_id.code))
        self._check_signing_allowed()
        self.check_access("write")
        staff = self._check_staff_may_sign()
        attachments = self.env[MODEL_IR_ATTACHMENT]
        signature_attachment = attachments.create(
            {"name": f"{self.code}-signature.png", "raw": signature, "res_model": self._name, "res_id": self.id}
        )
        staff_attachment = attachments.sudo().create(
            {
                "name": f"{self.code}-staff-signature.png",
                "raw": bytes(staff._signing_image().raw),
                "mimetype": "image/png",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        self.sudo().write(
            {
                "signature_attachment_id": signature_attachment.id,
                "staff_signature_attachment_id": staff_attachment.id,
                "signed_device_id": device.id if device else False,
                "signed_browser": browser,
            }
        )
        pdf, _report_type = self.env["ir.actions.report"]._render_qweb_pdf(HANDOVER_RECORD_REPORT, self.ids)
        pdf_attachment = attachments.create(
            {
                "name": f"{self.code}.pdf",
                "raw": pdf,
                "mimetype": "application/pdf",
                "res_model": self._name,
                "res_id": self.id,
            }
        )
        partner = self.request_id.customer_id.partner_id
        self.env["mail.message"].raise_event(
            EVENT_HANDOVER_RECORD_SIGNED,
            self,
            f"handover_record:{self.id}:signed",
            lambda env: env._("Handover record %s is attached.", self.code),
            subject=self.code,
            partners=partner,
            attachments=pdf_attachment,
        )
        # A sample staff did not record at the site was not handed over: it leaves the record and waits for another
        # collection. Deleting clears the whole cache, so it runs after the PDF and the notice have read the customer.
        (self.sample_ids - recorded).sudo().unlink()
        now = fields.Datetime.now()
        self.sudo().write(
            {
                "attachment_id": pdf_attachment.id,
                "signed_at": now,
                "sent_at": now if partner.email else False,
                "status": "signed",
            }
        )
        # A sample collected at the customer's site and recorded there as unusable or insufficient is settled now.
        self.env[MODEL_SAMPLE]._settle_at_site(self.sample_ids)
        # A record that leaves nothing to bring back ends its collection once signed: it handed over the rest of a
        # received sample handed over short, or every sample it lists was settled at the site.
        self.request_id._finish_collections()

    def _files_locked(self):
        """True when a record's signature and PDF can no longer change."""
        return any(record.status == "signed" for record in self)
