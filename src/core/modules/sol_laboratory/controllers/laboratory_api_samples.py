from odoo import http
from odoo.exceptions import AccessError

from odoo.addons.sol_laboratory.constants.laboratory_files import PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE, MODEL_SAMPLE_HANDOVER
from odoo.addons.sol_laboratory.services.laboratory_api import laboratory_api_route
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.mobile_documents import readable


class LaboratoryApiSamples(http.Controller):
    """Scanning a sample's label on Medilab Mobile: the sample as the person may see it, its handover to a department
    and its receipt by their department, the testing tasks of their department they claim on it, asking for it to be
    collected again and the photos taken when it is collected or received. A sample opened by a scanned label answers
    with the portion of that label."""

    @laboratory_api_route("/samples/lookup", ["GET"], "lookUpSample", permission=False)
    def look_up(self, device, _body, code):
        sample, portion = device.env[MODEL_SAMPLE]._from_label(code)
        return sample._mobile_detail(portion)

    @laboratory_api_route("/samples/receive", ["POST"], "receiveSample", permission=False)
    def receive(self, device, body):
        code = body["code"].strip()
        handover = device.env[MODEL_SAMPLE_HANDOVER].receive_by_label(code)
        _sample, portion = device.env[MODEL_SAMPLE]._search_by_label(code)
        return handover.sample_id._mobile_detail(portion)

    @laboratory_api_route("/sample-handovers", ["POST"], "handOverSamples", permission=False)
    def hand_over(self, device, body):
        handovers = device.env[MODEL_SAMPLE_HANDOVER]
        try:
            if "codes" in body:
                created = handovers.hand_over_by_labels(body["codes"], body["department_id"])
            else:
                created = handovers.hand_over(body["sample_ids"], body["department_id"])
        except AccessError as error:
            raise LaboratoryFileError(PERMISSION_DENIED, error.args[0]) from error
        return {"samples": [sample._mobile_detail() for sample in created.sample_id]}

    @laboratory_api_route("/samples/<int:sample_id>", ["GET"], "getSample", permission=False)
    def get_sample(self, device, _body, sample_id):
        return readable(device.env[MODEL_SAMPLE].browse(sample_id))._mobile_detail()

    @laboratory_api_route("/samples/<int:sample_id>/claim", ["POST"], "claimSampleTasks", permission=False)
    def claim(self, device, body, sample_id, code=None):
        sample = readable(device.env[MODEL_SAMPLE].browse(sample_id))
        portion = sample._scanned_portion(code)
        sample._claim_from_phone(body["task_ids"])
        return sample._mobile_detail(portion)

    @laboratory_api_route("/samples/<int:sample_id>/collect-again", ["POST"], "collectSampleAgain", permission=False)
    def collect_again(self, device, _body, sample_id, code=None):
        sample = readable(device.env[MODEL_SAMPLE].browse(sample_id))
        portion = sample._scanned_portion(code)
        sample._collect_again_from_phone()
        return sample._mobile_detail(portion)

    @laboratory_api_route("/samples/<int:sample_id>/photos", ["GET"], "listSamplePhotos", permission=False)
    def list_photos(self, device, _body, sample_id):
        sample = readable(device.env[MODEL_SAMPLE].browse(sample_id))
        return {"photos": sample._mobile_photos()._mobile_values()}

    @laboratory_api_route("/samples/<int:sample_id>/photos", ["POST"], "attachSamplePhoto", permission=False)
    def attach_photo(self, device, body, sample_id, idempotency_key=None):
        sample = readable(device.env[MODEL_SAMPLE].browse(sample_id))
        return sample._attach_photo_from_phone(device, body, idempotency_key)._mobile_values()[0]
