from odoo import http

from odoo.addons.sol_laboratory.constants.medilab_mobile import HANDOVER_RECORD_PAGE_SIZE
from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_PACKAGING_TYPE
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.mobile_documents import readable


class LaboratoryApiHandoverRecords(http.Controller):
    """Handover records on Medilab Mobile: the records the person may read, what staff record of each sample at the
    customer's site, the packaging types they choose from, the customer's signature on one and the correction of a
    signed one."""

    @laboratory_api_route("/handover-records", ["GET"], "listHandoverRecords", permission=False)
    def list_records(self, device, _body, status, after=None, limit=None):
        page_size = int(limit or HANDOVER_RECORD_PAGE_SIZE)
        offset = int(after or 0)
        records, more = device.env[MODEL_HANDOVER_RECORD]._mobile_page(status, offset, page_size)
        return {"records": records._mobile_values(), "next_after": offset + page_size if more else None}

    @laboratory_api_route("/handover-records/<int:record_id>", ["GET"], "getHandoverRecord", permission=False)
    def get_record(self, device, _body, record_id):
        return readable(device.env[MODEL_HANDOVER_RECORD].browse(record_id))._mobile_detail()

    @laboratory_api_route(
        "/handover-records/<int:record_id>/preview", ["GET"], "previewHandoverRecord", permission=False
    )
    def preview_record(self, device, _body, record_id):
        return readable(device.env[MODEL_HANDOVER_RECORD].browse(record_id))._mobile_preview()

    @laboratory_api_route(
        "/handover-records/<int:record_id>/samples/<int:sample_id>", ["PUT"], "recordHandoverSample", permission=False
    )
    def record_sample(self, device, body, record_id, sample_id):
        record = readable(device.env[MODEL_HANDOVER_RECORD].browse(record_id))
        record._record_at_site_from_phone(sample_id, body)
        return record._mobile_detail()

    @laboratory_api_route(
        "/handover-records/<int:record_id>/correct", ["POST"], "correctHandoverRecord", permission=False
    )
    def correct_record(self, device, _body, record_id):
        record = readable(device.env[MODEL_HANDOVER_RECORD].browse(record_id))
        return record._correct_from_phone()._mobile_detail()

    @laboratory_api_route("/handover-records/<int:record_id>/sign", ["POST"], "signHandoverRecord", permission=False)
    def sign_record(self, device, body, record_id):
        record = readable(device.env[MODEL_HANDOVER_RECORD].browse(record_id))
        record._sign_from_phone(device, body)
        return record._mobile_detail()

    @laboratory_api_route("/packaging-types", ["GET"], "listPackagingTypes", permission=False)
    def list_packaging_types(self, device, _body):
        return {"packaging_types": device.env[MODEL_PACKAGING_TYPE]._mobile_values()}
