from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import models
from odoo.tools import format_date

from odoo.addons.sol_laboratory.constants.catalog import KIND_ACCREDITATION
from odoo.addons.sol_laboratory.constants.jobs import CERTIFICATE_EXPIRY_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_MAIL_MESSAGE,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SCHEDULED_JOB,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_CERTIFICATE_EXPIRY

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_scheduled_job as ScheduledJobBase
else:
    ScheduledJobBase = object


# Tác Vụ Định Kỳ
class ScheduledJob(models.Model, ScheduledJobBase):
    _inherit = MODEL_SCHEDULED_JOB

    def _certificate_expiry_window(self):
        """Today in the laboratory and the last day whose registrations and designations are warned."""
        certificates = self.env[MODEL_ACCREDITATION_CERTIFICATE]
        today = certificates._laboratory_today()
        days = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("certificate_warning_days")
        return today, today + timedelta(days=days)

    def _queue_certificate_expiry(self):
        today, horizon = self._certificate_expiry_window()
        certificates = (
            self.env[MODEL_ACCREDITATION_CERTIFICATE]
            .sudo()
            .search([("kind", "!=", KIND_ACCREDITATION), ("valid_until", ">=", today), ("valid_until", "<=", horizon)])
        )
        # One item for the warning before and one for the warning on each last valid day, so a renewed record is warned
        # again however often the job runs.
        for certificate in certificates:
            kind = "today" if certificate.valid_until == today else "soon"
            item_key = f"certificate:{certificate.id}:{certificate.valid_until}:{kind}"
            self.queue(CERTIFICATE_EXPIRY_JOB, item_key, certificate)

    def _handle_certificate_expiry(self, item):
        certificate = item._document()
        if (
            not certificate
            or not certificate.exists()
            or not certificate.active
            or certificate.kind == KIND_ACCREDITATION
            or not certificate.valid_until
        ):
            return
        today, horizon = self._certificate_expiry_window()
        if not today <= certificate.valid_until <= horizon:
            return
        kind = "today" if certificate.valid_until == today else "soon"

        def body(env):
            date = format_date(env, certificate.valid_until)
            if kind == "today":
                return env._(
                    "The registration or designation %(name)s expires today, %(date)s. From tomorrow its mark is no "
                    "longer printed on reports.",
                    name=certificate.display_name,
                    date=date,
                )
            return env._(
                "The registration or designation %(name)s expires on %(date)s. Renew it before then, or its mark "
                "is no longer printed on reports.",
                name=certificate.display_name,
                date=date,
            )

        self.env[MODEL_MAIL_MESSAGE].raise_event(
            EVENT_CERTIFICATE_EXPIRY,
            certificate,
            f"certificate:{certificate.id}:{certificate.valid_until}:{kind}",
            body,
        )
