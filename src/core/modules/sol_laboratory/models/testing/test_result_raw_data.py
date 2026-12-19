from typing import TYPE_CHECKING

from odoo import models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.result_files import PHONE_SIGNING_CONTEXT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultBase
else:
    TestResultBase = object


# Kết Quả Thử Nghiệm: the raw data its machine requires before the result is sent.
class TestResultRawData(models.Model, TestResultBase):
    _inherit = MODEL_TEST_RESULT

    def _check_signable(self):
        super()._check_signable()
        if (
            self.status == STATE_NONE
            and self.sudo().machine_id.raw_data_required
            and not self.sudo().file_version_ids
            and not self.env.context.get(PHONE_SIGNING_CONTEXT)
        ):
            raise UserError(
                self.env._(
                    "%s requires the raw data the result was measured into: link its file before sending the result.",
                    self.sudo().machine_id.display_name,
                )
            )
