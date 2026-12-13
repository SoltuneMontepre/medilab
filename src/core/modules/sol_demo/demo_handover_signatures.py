from odoo import fields
from odoo.tools import SQL

from .demo_signatures import signature_image
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_IR_ATTACHMENT,
    MODEL_SAMPLE_PORTION,
)
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The handover records the customer signed, by the end of their xml id.
SIGNED_RECORDS = ("signed", "fewer", "excess", "collected", "label_scan", "portions")
# The phone the customer signs on.
SIGNING_PHONE = "sol_demo.demo_laboratory_device_sample_delivery_staff_phone"


def seed_handover_signatures(env):
    """Complete each signed demo handover record as the customer's signing does: the customer's signature of their name,
    a copy of the staff member's signature, the PDF that prints both, and when it was emailed. A record is completed
    once its staff member keeps a signature. Safe to run again."""
    for name in SIGNED_RECORDS:
        record = reference_as(
            env[MODEL_HANDOVER_RECORD], f"sol_demo.demo_handover_record_{name}", raise_if_not_found=False
        )
        if record:
            _complete(env, record)


def sign_split_samples(env, samples):
    """Have the customer sign the draft handover records that list the samples the laboratory splits into portions,
    as printing their labels needs, and complete each as the customer's signing does. Safe to run again."""
    portions = env[MODEL_SAMPLE_PORTION]
    split = samples.sudo().filtered(
        lambda sample: not sample.label_ready and (bool(sample.portion_ids) or len(portions._plan_portions(sample)) > 1)
    )
    attachments = env[MODEL_IR_ATTACHMENT].sudo()
    for record in split.handover_line_ids.record_id.filtered(lambda record: record.status == "draft"):
        signature = attachments.create(
            {
                "name": f"{record.code}-signature.png",
                "raw": signature_image(record.handed_over_by_name),
                "mimetype": "image/png",
                "res_model": record._name,
                "res_id": record.id,
            }
        )
        record.write(
            {
                "status": "signed",
                "signed_at": fields.Datetime.now(),
                "signed_device_id": env.ref(SIGNING_PHONE).id,
                "signature_attachment_id": signature.id,
            }
        )
        _complete(env, record)


def _complete(env, record):
    """Give a signed record the customer's signature of their name, a copy of its staff member's signature, its PDF and
    when it was emailed; a record completed before, or whose staff member keeps no signature, is left as it is."""
    if record.status != "signed" or record.staff_signature_attachment_id:
        return
    staff_signature = record.received_by_id._signing_image()
    if not staff_signature:
        return
    record = record.sudo()
    attachments = env[MODEL_IR_ATTACHMENT].sudo()
    record.signature_attachment_id.raw = signature_image(record.handed_over_by_name)
    staff = attachments.create(
        {
            "name": f"{record.code}-staff-signature.png",
            "raw": bytes(staff_signature.raw),
            "mimetype": "image/png",
            "res_model": record._name,
            "res_id": record.id,
        }
    )
    _write_signed(record, staff_signature_attachment_id=staff.id)
    pdf, _report_type = env["ir.actions.report"]._render_qweb_pdf(HANDOVER_RECORD_REPORT, record.ids)
    document = record.attachment_id
    if document:
        document.write({"raw": pdf, "mimetype": "application/pdf"})
    else:
        document = attachments.create(
            {
                "name": f"{record.code}.pdf",
                "raw": pdf,
                "mimetype": "application/pdf",
                "res_model": record._name,
                "res_id": record.id,
            }
        )
    sent_at = record.signed_at if record.request_id.customer_id.partner_id.email else None
    _write_signed(record, attachment_id=document.id, sent_at=sent_at)


def _write_signed(record, **values):
    """Set fields of a signed record, which its write refuses once it is signed."""
    assignments = SQL(", ").join(SQL("%s = %s", SQL.identifier(name), value) for name, value in values.items())
    record.env.cr.execute(SQL("UPDATE %s SET %s WHERE id = %s", SQL.identifier(record._table), assignments, record.id))
    record.invalidate_recordset()
