import logging

from odoo import api, models
from odoo.api import SUPERUSER_ID
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE

_logger = logging.getLogger(__name__)

# What a receipt, a rejection or a hold on arrival recorded on a sample, cleared when it goes back to expected.
RECEIPT_VALUES = {
    "status": "expected",
    "received_at": False,
    "received_by_id": False,
    "received_count": False,
    "packaging_type_id": False,
    "condition": False,
    "condition_note": False,
    "storage_location": False,
    "recollection_requested_at": False,
    "recollection_requested_by_id": False,
}


def migrate(cr, _version):
    # Samples of a draft test request could be received, rejected or put on hold, which starts work on a request the
    # laboratory has not confirmed. They go back to expected. A sample already labelled, handed over to a department or
    # signed for on a handover record has gone further, so it stays as it is and is logged for a person to settle.
    env = api.Environment(cr, SUPERUSER_ID, {})
    samples = env[MODEL_SAMPLE].search(
        Domain("request_id.status", "=", "draft") & Domain("status", "in", ("received", "rejected", "on_hold"))
    )
    if not samples:
        return
    settled = samples.filtered(
        lambda sample: bool(
            sample.label_printed_at
            or sample.handover_ids
            or sample.handover_line_ids.filtered(lambda line: line.record_id.status == "signed")
        )
    )
    for sample in settled:
        _logger.warning(
            "Sample %s of draft test request %s is %s and already labelled or handed over, so it stays as it is.",
            sample.code,
            sample.request_id.code,
            sample.status,
        )
    reset = samples - settled
    if not reset:
        return
    reset._open_collection_tasks().write({"status": "cancelled"})
    # Past the sample's own write, which a reset of its status is not meant to go through; the audit trail still records
    # the change.
    before = reset._audit_values()
    models.BaseModel.write(reset, RECEIPT_VALUES)
    reset._audit_log("edit", reset._audit_changes(before, reset._audit_values()))
    _logger.info(
        "Samples %s of draft test requests are expected again.", ", ".join(sample.code or "" for sample in reset)
    )
