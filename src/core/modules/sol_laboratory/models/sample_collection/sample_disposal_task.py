from datetime import timedelta
from typing import TYPE_CHECKING

from odoo import api, models
from odoo.fields import Domain

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_CONFIG_SETTINGS, MODEL_SAMPLE, MODEL_TASK
from odoo.addons.sol_laboratory.constants.tasks import RETENTION_DUE_TRIGGER, SAMPLE_RETENTION_CODE

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SampleDisposalTaskBase
else:
    SampleDisposalTaskBase = object


# Mẫu: a sample to dispose of waits as a to-do of the department that keeps it, from the reminder days before a kept
# sample's retention ends, once a sample that is not kept is reported, or once a sample that reached the laboratory is
# cancelled.
class SampleDisposalTask(models.Model, SampleDisposalTaskBase):
    _name = MODEL_SAMPLE
    _inherit = MODEL_SAMPLE

    @api.model
    def _disposal_due_domain(self):
        """The samples testers are reminded to dispose of: kept ones whose retention ends within the reminder days or
        has ended, reported ones that are not kept, and cancelled ones that reached the laboratory."""
        days = self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("sample_retention_reminder_days")
        horizon = self._company_today() + timedelta(days=days)
        return (
            (Domain("status", "=", "retained") & Domain("retained_until", "<=", horizon))
            | (Domain("status", "=", "reported") & Domain("sample_type_id.is_retained", "=", False))
            | (Domain("status", "=", "cancelled") & Domain("condition", "!=", False))
        )

    def _open_disposal_tasks(self):
        """Give each of the samples testers are reminded to dispose of one to-do, in the department that keeps it, or else
        the department of the person who received it. A kept sample's to-do is due on the last day of its retention; any
        other is due by its type's default deadline."""
        tasks = self.env[MODEL_TASK].sudo()
        for sample in self.sudo().filtered_domain(self._disposal_due_domain()):
            if tasks.search_count(
                [
                    ("type_id.code", "=", SAMPLE_RETENTION_CODE),
                    ("document_model", "=", MODEL_SAMPLE),
                    ("document_id", "=", sample.id),
                ],
                limit=1,
            ):
                continue
            department = sample._retention_department() or sample.received_by_id.department_id
            if not department:
                continue
            values = (
                {"deadline": sample._company_datetime(sample.retained_until, 23, 59)}
                if sample.status == "retained"
                else {}
            )
            tasks._create_for_event(RETENTION_DUE_TRIGGER, document=sample, department=department, **values)
