from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_HANDOVER_RECORD, MODEL_TASK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_task as TaskCollectionMobileBase
else:
    TaskCollectionMobileBase = object


# Nhiệm Vụ: the samples a sample collection task is for, where they are taken from and what staff recorded of each at
# the customer's site, which Medilab Mobile shows so sample delivery staff fill the handover record and photograph each
# sample. It extends task_mobile, so it loads after it.
class TaskCollectionMobile(models.Model, TaskCollectionMobileBase):
    _name = MODEL_TASK
    _inherit = MODEL_TASK

    def _mobile_values(self):
        """A collection task's place is where its samples are taken from, when the task has no other."""
        values = super()._mobile_values()
        for task, task_values in zip(self, values, strict=True):
            if not task_values["location"]:
                locations = task._collection_samples().sampling_location_id
                task_values["location"] = ", ".join(location.display_name or "" for location in locations)
        return values

    def _mobile_detail(self):
        detail = super()._mobile_detail()
        samples = self._collection_samples()
        record = self._trip_record() if self.is_collection else self.env[MODEL_HANDOVER_RECORD]
        statuses = dict(samples._fields["status"]._description_selection(self.env))
        # What staff entered at the site, from the trip's record, read with full rights as its form shows it.
        entered = {line.sample_id.id: line for line in record.sudo().sample_ids}
        detail["samples"] = [
            {
                "id": sample.id,
                "code": sample.code or "",
                "sampling_location": sample.sampling_location_id.display_name or "",
                "status": sample.status,
                "status_label": statuses.get(sample.status or "", ""),
                "recorded": bool(sample.id in entered and entered[sample.id].condition),
                "missing_count": sample.missing_count,
            }
            for sample in samples
        ]
        detail["handover_record_id"] = record.id or None
        detail["handover_record_signed"] = record.sudo().status == "signed"
        return detail

    def _mobile_actions(self):
        actions = super()._mobile_actions()
        actions["arrive"] = self.can_confirm_arrival
        actions["fail"] = self.can_fail_collection
        # A trip ends on its samples' arrival or as a failed collection, never by hand.
        actions["done"] = actions["done"] and not self.is_collection
        return actions
