from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_SAMPLE_TEST_UNLOCK

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test_unlock as SampleTestUnlockBase
else:
    SampleTestUnlockBase = object


# Mở Khóa Chỉ Tiêu Ngoài Phạm Vi Công Nhận
class SampleTestUnlock(models.TransientModel, SampleTestUnlockBase):
    _name = MODEL_SAMPLE_TEST_UNLOCK
    _description = "Unlock Sample Tests Outside Accreditation"

    if not TYPE_CHECKING:
        # The locked sample tests the Lab Head lets go ahead.
        sample_test_ids = fields.Many2many(MODEL_SAMPLE_TEST, string="Sample Tests", required=True)
        # Why the laboratory tests them outside its accreditation scope.
        reason = fields.Text(required=True)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        context = self.env.context
        if "sample_test_ids" in fields_list and not values.get("sample_test_ids"):
            if context.get("active_model") == MODEL_SAMPLE_TEST and context.get("active_ids"):
                values["sample_test_ids"] = [fields.Command.set(context["active_ids"])]
        return values

    def action_unlock(self):
        self.ensure_one()
        self.sample_test_ids.action_unlock_accreditation(self.reason)
        return {"type": "ir.actions.act_window_close"}
