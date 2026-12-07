import base64
from typing import TYPE_CHECKING

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import SIGNATURE_MAX_BYTES
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_EXPECTED_SAMPLING,
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_PACKAGING_TYPE,
    MODEL_PERSON,
    MODEL_SAMPLE,
)
from odoo.addons.sol_laboratory.models.sample_collection.sample_handover_shortfall import AWAITING_HANDOVER_STATUSES
from odoo.addons.sol_laboratory.services.laboratory_api import api_datetime
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.mobile_documents import not_found
from odoo.addons.sol_laboratory.services.mobile_uploads import decoded_base64

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record as HandoverRecordMobileBase
else:
    HandoverRecordMobileBase = object


# Biên Bản Giao Nhận Mẫu: what Medilab Mobile reads of a handover record and the customer's signature it records, with
# the person's rights.
class HandoverRecordMobile(models.Model, HandoverRecordMobileBase):
    _name = MODEL_HANDOVER_RECORD
    _inherit = MODEL_HANDOVER_RECORD

    @api.model
    def _mobile_page(self, status, offset, limit):
        """A page of the records of the status the person may read, latest handover first, and whether another page
        follows."""
        records = self.search([("status", "=", status)], offset=offset, limit=limit + 1)
        return records[:limit], len(records) > limit

    @api.model
    def _mobile_waiting(self):
        """The draft records waiting for the customer's signature that the person, who took their samples, has them
        sign: those whose detail offers signing."""
        person = self.env[MODEL_PERSON]._current()
        drafts = self.search(
            [("status", "=", "draft"), ("sample_ids", "!=", False), ("received_by_id", "=", person.id)]
        )
        return drafts._filtered_access("write").filtered(lambda record: not record.signing_notice)

    def _mobile_values(self):
        """The records as Medilab Mobile lists them. The test request and the people are named as the web's list names
        them."""
        return [
            {
                "id": record.id,
                "code": record.code,
                "request": record.sudo().request_id.display_name or "",
                "handed_over_at": api_datetime(record.handed_over_at),
                "handed_over_by": record.handed_over_by_name,
                "status": record.status,
                "signed_at": api_datetime(record.signed_at),
            }
            for record in self
        ]

    def _mobile_detail(self):
        """The record with the samples it lists and what was handed over of each, the phone or the browser it was signed
        on and whether the person may have the customer sign it now."""
        self.ensure_one()
        customer_visible = self.env[MODEL_SAMPLE]._customer_visible()
        conditions = dict(self.sample_ids._fields["condition"]._description_selection(self.env))
        states = dict(self.sample_ids._fields["physical_state"]._description_selection(self.env))
        sampling_visible = self.env[MODEL_EXPECTED_SAMPLING]._has_permission("read")
        # The people are named as the web's form names them.
        named = self.sudo()
        return {
            **self._mobile_values()[0],
            "received_by": named.received_by_id.name or "",
            "signed_device": named.signed_device_id.name or named.signed_browser or "",
            "samples": [
                line._mobile_values(customer_visible, conditions, states, sampling_visible) for line in self.sample_ids
            ],
            "can_record": self.status == "draft" and bool(self._filtered_access("write")),
            "can_sign": self.status == "draft"
            and bool(self.sample_ids.filtered("condition"))
            and not self.signing_notice
            and bool(self._filtered_access("write"))
            and named.received_by_id == self.env[MODEL_PERSON]._current(),
            "corrected_record": {"id": named.corrected_record_id.id, "code": named.corrected_record_id.code}
            if named.corrected_record_id
            else None,
            "can_correct": self.can_correct,
        }

    def _correct_from_phone(self):
        """The draft record that corrects the signed record, as action_correct() opens it. A person who may not create
        records with their samples is refused as without the permission."""
        self.ensure_one()
        if not self._may_create_correction():
            raise LaboratoryFileError(
                PERMISSION_DENIED, self.env._("You may not correct handover record %s.", self.code)
            )
        return self._correct()

    def _record_at_site_from_phone(self, sample_id, values):
        """Record what staff see of a sample of the record's request at the customer's site: its physical state, the
        physical samples handed over, their packaging and its condition with a note, as the record's line of the
        sample, which this adds when the record has none. Checked with the person's rights."""
        self.ensure_one()
        if self.status != "draft":
            raise UserError(self.env._("A signed handover record cannot be changed. Create a new record instead."))
        lines = self.env[MODEL_HANDOVER_RECORD_SAMPLE]
        if not self._filtered_access("write") or not (
            lines._has_permission("create") and lines._has_permission("edit")
        ):
            raise LaboratoryFileError(
                PERMISSION_DENIED, self.env._("You may not record samples on handover record %s.", self.code)
            )
        # The sample is one of the record's request, which the person reads with the record.
        sample = self.env[MODEL_SAMPLE].sudo().browse(sample_id).exists()
        if not sample or sample.request_id != self.sudo().request_id:
            raise not_found(self.env)
        if not (sample.status in AWAITING_HANDOVER_STATUSES or sample.missing_count):
            raise UserError(self.env._("%s is no longer waiting to be handed over.", sample.code))
        condition = values["condition"]
        if condition != "good" and not (values.get("condition_note") or "").strip():
            raise UserError(self.env._("Enter why %s is not in good condition.", sample.code))
        packaging = self.env[MODEL_PACKAGING_TYPE].browse(values["packaging_type_id"]).exists()
        if not packaging.active:
            raise LaboratoryFileError(
                INVALID_REQUEST, self.env._("Choose a packaging type from the list for %s.", sample.code)
            )
        line_values = {
            "physical_state": values.get("physical_state") or False,
            "actual_count": values["actual_count"],
            "packaging_type_id": packaging.id,
            "condition": condition,
            "condition_note": values.get("condition_note") or False,
        }
        line = self.sample_ids.filtered(lambda line: bool(line.sample_id == sample))
        if line:
            line.write(line_values)
        else:
            lines.create({**line_values, "record_id": self.id, "sample_id": sample.id})

    def _sign_from_phone(self, device, values):
        """Record the customer's signature with the phone of the key as the device it was signed on. The record signed
        from this phone already answers as it is, so a signature sent again after a lost answer is not refused."""
        self.ensure_one()
        if self.status == "signed":
            if self.signed_device_id == device:
                return
            raise UserError(self.env._("Handover record %s is already signed.", self.code))
        if not self._filtered_access("write"):
            raise LaboratoryFileError(
                PERMISSION_DENIED, self.env._("You may not have handover record %s signed.", self.code)
            )
        signature = _decoded_signature(self.env, values["signature"])
        self._check_shown(values["preview_token"])
        self._sign(signature, device)

    def _mobile_preview(self):
        """The draft record as the PDF that will be issued, in base64, with the token signing it needs."""
        self.ensure_one()
        return {"token": self._preview_token(), "pdf": base64.b64encode(self._preview_pdf()).decode()}


def _decoded_signature(env, data):
    """The PNG of the signature the phone sent in base64; one over the limit is refused before it is decoded."""
    signature = decoded_base64(
        data,
        SIGNATURE_MAX_BYTES,
        env._("A signature can be at most 1 MiB."),
        env._("The signature is not valid base64."),
    )
    if guess_mimetype(signature) != "image/png":
        raise LaboratoryFileError(INVALID_REQUEST, env._("The signature is not a PNG image."))
    return signature
