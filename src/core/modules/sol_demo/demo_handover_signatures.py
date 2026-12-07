from odoo.tools import SQL

from .demo_signatures import signature_image
from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_IR_ATTACHMENT
from odoo.addons.sol_laboratory.constants.xml_ids import HANDOVER_RECORD_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

# The handover records the customer signed, by the end of their xml id.
SIGNED_RECORDS = ("signed", "fewer", "excess", "collected")


def seed_handover_signatures(env):
    """Complete each signed demo handover record as the customer's signing does: the customer's signature of their name,
    a copy of the staff member's signature, the PDF that prints both, and when it was emailed. A record is completed
    once its staff member keeps a signature. Safe to run again."""
    for name in SIGNED_RECORDS:
        record = reference_as(
            env[MODEL_HANDOVER_RECORD], f"sol_demo.demo_handover_record_{name}", raise_if_not_found=False
        )
        if not record or record.status != "signed" or record.staff_signature_attachment_id:
            continue
        staff_signature = record.received_by_id._signing_image()
        if not staff_signature:
            continue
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
