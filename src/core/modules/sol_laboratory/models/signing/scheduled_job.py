from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DIGITAL_SIGNING_MIXIN,
    MODEL_SCHEDULED_JOB,
    MODEL_SIGNING_CERTIFICATE,
    MODEL_SIGNING_TRANSACTION,
)
from odoo.addons.sol_laboratory.constants.signing import SIGNING_CERTIFICATES_JOB
from odoo.addons.sol_laboratory.models.system.scheduled_job import PermanentJobError
from odoo.addons.sol_laboratory.services.vnpt_smartca_client import VnptSmartcaRejected, VnptSmartcaWaiting

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object

# How long a queued signing that waits in the VNPT SmartCA app is put off; each run checks the app's signings first.
WAITING_DELAY = timedelta(minutes=5)


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _run_batch(self):
        if self.key == SIGNING_CERTIFICATES_JOB and self.env[MODEL_DIGITAL_SIGNING_MIXIN]._digital_signing_enabled():
            # The alerts read the validity already stored, so they are raised while VNPT SmartCA is down too.
            self.env[MODEL_SIGNING_CERTIFICATE]._alert()
            self.queue(SIGNING_CERTIFICATES_JOB, f"refresh:{fields.Date.today()}")
        return super()._run_batch()

    def _queue_digital_signing_sign(self):
        # Signings waiting in the VNPT SmartCA app are finished, refused or queued as outages, which this run retries.
        self.env[MODEL_SIGNING_TRANSACTION]._check_waiting()

    def _handle_digital_signing_sign(self, item):
        document = item._document()
        if document and document.exists() and document.digital_signing_pending:
            try:
                document._digital_sign()
            except VnptSmartcaWaiting:
                return fields.Datetime.now() + WAITING_DELAY
            except VnptSmartcaRejected as error:
                # Asking again would send the holder who refused a new request in the app.
                raise PermanentJobError(str(error)) from error
        return None

    def _handle_digital_signing_certificates(self, item):
        certificates = self.env[MODEL_SIGNING_CERTIFICATE]
        certificates._refresh()
        certificates._alert()
