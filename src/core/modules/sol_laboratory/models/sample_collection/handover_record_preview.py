import hashlib
import json
from typing import TYPE_CHECKING

from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SIGNING,
    MODEL_PERSON,
    MODEL_SIGNING_CONFIRMATION,
)
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record as HandoverRecordPreviewBase
else:
    HandoverRecordPreviewBase = object


# Biên Bản Giao Nhận Mẫu: the draft record shown to the customer as the PDF that will be issued before they sign it,
# with a token that proves the record they sign is the one they were shown.
class HandoverRecordPreview(models.Model, HandoverRecordPreviewBase):
    _name = MODEL_HANDOVER_RECORD
    _inherit = MODEL_HANDOVER_RECORD

    if not TYPE_CHECKING:
        # Fingerprint of what the record's PDF prints now, which a customer's signature names as the record shown.
        preview_token = fields.Char(compute="_compute_preview_token")

    def _compute_preview_token(self):
        for record in self:
            record.preview_token = record._preview_token() if record.id else False

    def _printed_values(self):
        """What the record's PDF prints, apart from the signatures, read with full rights as it prints."""
        self.ensure_one()
        record = self.sudo()
        return [
            record.code,
            record.request_id.code,
            fields.Datetime.to_string(record.handed_over_at),
            record.handed_over_by_name,
            record.received_by_id.name,
            record.request_id.customer_id.partner_id.lang,
            [
                [
                    line.sample_id.code,
                    line.sample_id.sample_type_id.display_name,
                    line.sample_id.customer_sample_name,
                    line.expected_count,
                    line.actual_count,
                    line.physical_state,
                    line.packaging_type_id.id,
                    line.condition,
                    line.condition_note,
                ]
                for line in record.sample_ids.filtered("condition").sorted("id")
            ],
        ]

    def _preview_token(self):
        """A fingerprint of what the record prints; it changes whenever the PDF the customer would read changes."""
        self.ensure_one()
        printed = json.dumps(self._printed_values(), default=str, ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(printed.encode()).hexdigest()

    def _preview_pdf(self, token=None):
        """The draft record as the PDF that will be issued, without the signatures yet; with a token, only while the
        record still prints what that token was given for."""
        self.ensure_one()
        self.check_access("read")
        if self.status != "draft":
            raise UserError(self.env._("Handover record %s is signed; open its PDF instead.", self.code))
        if not self.sample_ids:
            raise UserError(self.env._("Add the samples to handover record %s before showing it.", self.code))
        if not self.sample_ids.filtered("condition"):
            raise UserError(
                self.env._("Record the condition of the samples on handover record %s before showing it.", self.code)
            )
        if token is not None:
            self._check_shown(token)
        pdf, _report_type = self.env["ir.actions.report"]._render_qweb_pdf(HANDOVER_RECORD_REPORT, self.ids)
        return pdf

    def _check_shown(self, token):
        """Refuse a signature unless the customer was shown the record as it prints now."""
        self.ensure_one()
        if not token or token != self._preview_token():
            raise UserError(
                self.env._(
                    "Handover record %s changed after it was shown, or was not shown. Show it to the customer again "
                    "before they sign.",
                    self.code,
                )
            )

    def action_open_customer_signing(self):
        """The web's signing screen: the record as its PDF, which the customer reads to its end before signing. The
        staff member who took the samples confirms with a code of their signing authenticator first, which then opens
        the screen."""
        self.ensure_one()
        self._check_signing_allowed()
        person = self._check_staff_ready()
        self._preview_pdf()
        if not person._signing_window_open():
            return self.env[MODEL_SIGNING_CONFIRMATION]._open(self)
        signing = self.env[MODEL_HANDOVER_RECORD_SIGNING].create(
            {"record_id": self.id, "preview_token": self._preview_token()}
        )
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Customer's Signature"),
            "res_model": MODEL_HANDOVER_RECORD_SIGNING,
            "res_id": signing.id,
            "views": [[False, "form"]],
            "target": "new",
        }

    def _check_staff_ready(self):
        """Refuse having the customer sign unless the person took the samples and keeps a signature image and a
        signing authenticator."""
        self.ensure_one()
        person = self.env[MODEL_PERSON]._current()
        if person != self.sudo().received_by_id:
            raise UserError(
                self.env._(
                    "Only %s, who took the samples, has the customer sign handover record %s.",
                    self.sudo().received_by_id.name,
                    self.code,
                )
            )
        person._signing_check_ready()
        return person
