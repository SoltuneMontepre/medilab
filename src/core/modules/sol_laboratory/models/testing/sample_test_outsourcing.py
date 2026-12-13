from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE_TEST, MODEL_SUBCONTRACT_DISPATCH
from odoo.addons.sol_laboratory.models.testing.sample_test import OPEN_SAMPLE_STATUSES, OPEN_STATUSES

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestOutsourcingBase
else:
    SampleTestOutsourcingBase = object


# Chỉ Tiêu Của Mẫu: who may send a sample test to a subcontractor, and when.
class SampleTestOutsourcing(models.Model, SampleTestOutsourcingBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # True when the current user may outsource the test now: it is waiting, assigned or started without a result,
        # the laboratory holds its sample and it has a subcontracted way, they create dispatches, and it is suggested
        # for outsourcing or their department, or the Lab Head, tests it.
        can_outsource = fields.Boolean(compute="_compute_can_outsource")

    @api.depends_context("uid")
    @api.depends("status", "outsourcing_suggested", "result_ids", "sample_id.status")
    def _compute_can_outsource(self):
        creates = self.env[MODEL_SUBCONTRACT_DISPATCH]._has_permission("create")
        for test in self:
            test.can_outsource = (
                creates
                and test.status in OPEN_STATUSES
                and test.sudo().sample_id.status in OPEN_SAMPLE_STATUSES
                and not test.sudo().result_ids
                and bool(test.sudo().outsourcing_method_ids)
                and (test.outsourcing_suggested or test.tested_by_my_department)
            )
