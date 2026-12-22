from typing import TYPE_CHECKING

from odoo import api, models
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sol_laboratory.constants.approvals import STATE_NONE, STATE_REQUESTED
from odoo.addons.sol_laboratory.constants.departments import DEPARTMENT_DOMAIN
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT, MODEL_PERSON, MODEL_TASK, MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.tasks import APPROVE_ACTION, OUTSOURCED_RESULT_TRIGGER, RESULT_SENT_TRIGGER
from odoo.addons.sol_laboratory.services.translations import in_every_language

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result as TestResultTaskBase
else:
    TestResultTaskBase = object


# Kết Quả Thử Nghiệm: a result sent for approval waits for the head of its department in a task until it is decided; its
# tester withdrawing it cancels the task.
class TestResultTask(models.Model, TestResultTaskBase):
    _inherit = MODEL_TEST_RESULT

    def _approval_set_state(self, state):
        # Sent for approval, or sent back to it by the lab head's rejection of the report.
        sent = self.status != STATE_REQUESTED and state == STATE_REQUESTED
        return_value = super()._approval_set_state(state)
        tasks = self.env[MODEL_TASK]
        if sent:
            self._open_approval_task()
        elif state == STATE_NONE:
            tasks._cancel_for_document(self, APPROVE_ACTION)
        elif state != STATE_REQUESTED:
            tasks._close_for_document(self, APPROVE_ACTION)
        return return_value

    @api.model
    def _open_missing_approval_tasks(self):
        """Give each result waiting for approval the approval task it lacks, such as a result tested in the laboratory
        sent before those had one. A result of a cancelled test waits for nobody."""
        results = self.sudo().search([("status", "=", STATE_REQUESTED), ("sample_test_id.status", "!=", "cancelled")])
        for result in results:
            result._open_approval_task()

    def _open_approval_task(self):
        """Put an approval task in the queue of the department that approves the result: the one that outsourced the
        test, else the one the test belongs to, or the first department when there is none. A result that has an open
        one keeps it."""
        self.ensure_one()
        result = self.sudo()
        open_tasks = self.env[MODEL_TASK]._system_tasks_of(result, APPROVE_ACTION)
        if open_tasks:
            return open_tasks
        department = result._approval_department() or self.env[MODEL_DEPARTMENT].sudo().search(
            safe_eval(DEPARTMENT_DOMAIN), limit=1
        )
        if result.sample_test_id.subcontractor_id:
            return result._open_outsourced_approval_task(department)
        return result._open_laboratory_approval_task(department)

    def _open_outsourced_approval_task(self, department):
        """The approval task of a subcontractor's result, given to the person who outsourced the test when they may
        approve the result."""
        test = self.sample_test_id
        tasks = self.env[MODEL_TASK]._create_for_event(
            OUTSOURCED_RESULT_TRIGGER,
            document=self,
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
        reviewer = test.outsourced_by_id
        if reviewer.user_id and self.with_user(reviewer.user_id).approval_can_sign:
            tasks.write({"assignee_id": reviewer.id, "assigned_by_id": reviewer.id, "status": "assigned"})
        return tasks

    def _open_laboratory_approval_task(self, department):
        """The approval task of a result tested in the laboratory, given at once to the head of the department when they
        may approve the result, so it never waits in the queue of the testers, who cannot."""
        test = self.sample_test_id
        head = self._approving_head(department)
        return self.env[MODEL_TASK]._create_for_event(
            RESULT_SENT_TRIGGER,
            document=self,
            department=department,
            name=in_every_language(
                self.env,
                lambda lang: self.with_context(lang=lang).env._(
                    "Approve %(parameter)s result of %(sample)s",
                    parameter=test.parameter_id.with_context(lang=lang).name,
                    sample=test.sample_id.code,
                ),
            ),
            **({"assignee_id": head.id} if head else {}),
        )

    def _approving_head(self, department):
        """The head of the department when they may approve the result now, else the only person of the department who
        may; nobody otherwise, and the task waits in the department's queue."""
        people = self.env[MODEL_PERSON].sudo()
        head = (
            people.search([("employee_id", "=", department.manager_id.id)], limit=1)
            if department.manager_id
            else people
        )
        if head.user_id and self.with_user(head.user_id).approval_can_sign:
            return head
        approvers = people.search([("department_id", "=", department.id), ("user_id", "!=", False)]).filtered(
            lambda person: person.active and self.with_user(person.user_id).approval_can_sign
        )
        return approvers if len(approvers) == 1 else people
