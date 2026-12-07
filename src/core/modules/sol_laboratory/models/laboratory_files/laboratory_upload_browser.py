from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.laboratory_bucket import PART_SIZE
from odoo.addons.sol_laboratory.constants.models import MODEL_LABORATORY_UPLOAD

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_laboratory_upload as LaboratoryUploadBrowserBase
else:
    LaboratoryUploadBrowserBase = object


# Tải Lên Tệp: an upload from the browser, as a result's form follows it.
class LaboratoryUploadBrowser(models.Model, LaboratoryUploadBrowserBase):
    _inherit = MODEL_LABORATORY_UPLOAD

    def _browser_values(self):
        self.ensure_one()
        upload = self.sudo()
        return {
            "id": upload.id,
            "status": upload.status,
            "failure_code": upload.failure_code or None,
            "part_size": PART_SIZE,
            "part_count": upload._part_count() if upload.multipart_id else 0,
        }
