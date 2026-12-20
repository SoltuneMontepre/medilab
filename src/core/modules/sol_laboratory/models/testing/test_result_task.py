from typing import TYPE_CHECKING

from odoo import models
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sol_laboratory.constants.approvals import STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_TASK, MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.tasks import APPROVE_ACTION, OUTSOURCED_RESULT_TRIGGER
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultTaskBase
else:
    TestResultTaskBase = object


# Kết Quả Thử Nghiệm: a subcontractor's result waits for the head of the department in a task until it is decided.
class TestResultTask(models.Model, TestResultTaskBase):
    _inherit = MODEL_TEST_RESULT

    def _approval_set_state(self, state):
        outsourced = bool(self.sudo().sample_test_id.subcontractor_id)
        # Sent for approval, or sent back to it by the lab head's rejection of the report.
        sent = outsourced and self.status != STATE_REQUESTED and state == STATE_REQUESTED
        return_value = super()._approval_set_state(state)
        tasks = self.env[MODEL_TASK]
        if sent:
            self._open_approval_task()
        elif state != STATE_REQUESTED:
            tasks._close_for_document(self, APPROVE_ACTION)
        return return_value

    def _open_approval_task(self):
        """Put an approval task in the queue of the department that tests the result's way, or of the first
        department when the test belongs to none."""
        self.ensure_one()
        result = self.sudo()
        test = result.sample_test_id
        department = test._testing_department() or self.env[MODEL_DEPARTMENT].sudo().search(
            safe_eval(DEPARTMENT_DOMAIN), limit=1
        )
        return self.env[MODEL_TASK]._create_for_event(
            OUTSOURCED_RESULT_TRIGGER,
            document=result,
            department=department,
            name=in_every_language(
                self.env,
                lambda lang: self.with_context(lang=lang).env._(
                    "Approve %(parameter)s result of %(sample)s from %(subcontractor)s",
                    parameter=test.parameter_id.with_context(lang=lang).name,
                    sample=test.sample_id.code,
                    subcontractor=test.subcontractor_id.with_context(lang=lang).name,
                ),
            ),
        )
