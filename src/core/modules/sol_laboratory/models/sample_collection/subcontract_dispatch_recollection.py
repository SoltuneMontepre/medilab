from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchRecollectionBase
else:
    SubcontractDispatchRecollectionBase = object


# Phiếu Gửi Thầu Phụ: a sent dispatch that is cancelled, as when its delivery fails, gives the heads of the departments of
# its tests a task to ask for their samples again, which ends once the tests go in another dispatch.
class SubcontractDispatchRecollection(models.Model, SubcontractDispatchRecollectionBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    @api.model_create_multi
    def create(self, vals_list):
        dispatches = super().create(vals_list)
        dispatches.sudo().sample_test_ids.sample_id._cancel_unneeded_recollection_tasks()
        return dispatches

    def write(self, vals):
        result = super().write(vals)
        if vals.get("status") == "cancelled":
            for dispatch in self.sudo().filtered("sent_date"):
                dispatch.sample_test_ids.sample_id._open_recollection_tasks(dispatch.sample_test_ids)
        if "sample_test_ids" in vals:
            self.sudo().sample_test_ids.sample_id._cancel_unneeded_recollection_tasks()
        return result
