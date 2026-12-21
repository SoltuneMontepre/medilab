from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CHANGE_REQUEST_CORRECTOR,
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_CHANGE_REQUEST_RAISE_LINE,
    MODEL_DEPARTMENT,
    MODEL_PERSON,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_change_request_raise as ChangeRequestRaiseBase
    from medilab_model_types import Model_medilab_change_request_raise_line as ChangeRequestRaiseLineBase
else:
    ChangeRequestRaiseBase = object
    ChangeRequestRaiseLineBase = object


# Tạo Yêu Cầu Thay Đổi
class ChangeRequestRaise(models.TransientModel, ChangeRequestRaiseBase):
    _name = MODEL_CHANGE_REQUEST_RAISE
    _description = "Raise a Change Request"

    if not TYPE_CHECKING:
        # Technical name of the document to change.
        document_model = fields.Char(required=True)
        # Id of the version of the document to change.
        document_id = fields.Many2oneReference(model_field="document_model", required=True)
        # The document to change, shown so the person sees what the request is about.
        document_name = fields.Char(compute="_compute_document_name")
        # For a report: the results printed on it, which the person may choose to correct; each chosen one is corrected
        # through its own change request, which joins the report's. None chosen asks for a change of the report itself.
        line_ids = fields.One2many(MODEL_CHANGE_REQUEST_RAISE_LINE, "raise_id", string="What to Change")
        # Whether the request may be raised: a person who chooses results from a report's table chooses at least one.
        can_raise = fields.Boolean(compute="_compute_can_raise")
        # What to change.
        requested_change = fields.Text(string="Details")
        # Why the change is needed.
        reason = fields.Text()
        # For a result: the department testing it, whose people may correct it.
        corrector_department_id = fields.Many2one(MODEL_DEPARTMENT, compute="_compute_corrector_department")
        # For a result: the person chosen in the dialog to correct it, among the department's people.
        corrector_choice_id = fields.Many2one(MODEL_CHANGE_REQUEST_CORRECTOR, string="Corrector", ondelete="set null")
        # For a result: who corrects it once the request is approved; empty leaves it in the department's queue.
        corrector_id = fields.Many2one(
            MODEL_PERSON, string="Corrector Person", compute="_compute_corrector", store=True, readonly=False
        )

    @api.depends("corrector_choice_id")
    def _compute_corrector(self):
        for wizard in self:
            wizard.corrector_id = wizard.corrector_choice_id.person_id

    @api.depends("document_model", "document_id")
    def _compute_document_name(self):
        for wizard in self:
            document = wizard.document_model in self.env and dynamic_model(self.env, wizard.document_model).browse(
                wizard.document_id
            )
            wizard.document_name = document.sudo().display_name if document else False

    @api.depends("document_model", "document_id")
    def _compute_corrector_department(self):
        for wizard in self:
            result = wizard._result()
            wizard.corrector_department_id = result.sample_test_id._testing_department() if result else False

    def _result(self):
        # The result the request corrects; empty for another document.
        self.ensure_one()
        if self.document_model != MODEL_TEST_RESULT or not self.document_id:
            return self.env[MODEL_TEST_RESULT].sudo()
        return self.env[MODEL_TEST_RESULT].sudo().browse(self.document_id).exists()

    @api.depends("document_model", "line_ids.selected")
    def _compute_can_raise(self):
        chooses = self.env.user.has_group("sol_laboratory.group_permission_test_result_edit_all")
        for wizard in self:
            wizard.can_raise = not (
                chooses and wizard.document_model == MODEL_TEST_REPORT and not wizard.line_ids.filtered("selected")
            )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if values.get("document_model") == MODEL_TEST_RESULT and values.get("document_id"):
            result = self.env[MODEL_TEST_RESULT].sudo().browse(values["document_id"]).exists()
            values["corrector_choice_id"] = self._default_choice(result).id if result else False
        if values.get("document_model") == MODEL_TEST_REPORT and values.get("document_id"):
            report = self.env[MODEL_TEST_REPORT].sudo().browse(values["document_id"])
            values["line_ids"] = [
                (
                    0,
                    0,
                    {"result_id": result.id, "corrector_choice_id": self._default_choice(result).id},
                )
                for result in report.result_ids
            ]
        return values

    @api.model
    def _default_choice(self, result):
        """The choice of the result's default corrector, after offering every person of the department testing it."""
        return self.env[MODEL_CHANGE_REQUEST_CORRECTOR]._choice(
            result.sample_test_id._testing_department(), result._default_corrector()
        )

    def action_select_all(self):
        return self._select(True)

    def action_clear(self):
        return self._select(False)

    def _select(self, selected):
        self.ensure_one()
        self.line_ids.selected = selected
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Request a Change"),
            "res_model": MODEL_CHANGE_REQUEST_RAISE,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_raise(self):
        self.ensure_one()
        if not self.can_raise:
            raise UserError(self.env._("Choose the results to correct."))
        chosen = self.line_ids.filtered("selected").result_id
        if self.document_model == MODEL_TEST_REPORT and chosen:
            requests = self.env[MODEL_CHANGE_REQUEST]
            for line in self.line_ids.filtered("selected"):
                requests |= self.env[MODEL_CHANGE_REQUEST]._raise(
                    MODEL_TEST_RESULT,
                    line.result_id.id,
                    line.change or self.requested_change,
                    self.reason,
                    corrector=line.corrector_id,
                )
            return requests[0]._get_records_action()
        request = self.env[MODEL_CHANGE_REQUEST]._raise(
            self.document_model, self.document_id, self.requested_change, self.reason, corrector=self.corrector_id
        )
        return request._get_records_action()


# Dòng Yêu Cầu Thay Đổi: a result printed on the report that the person may choose to correct.
class ChangeRequestRaiseLine(models.TransientModel, ChangeRequestRaiseLineBase):
    _name = MODEL_CHANGE_REQUEST_RAISE_LINE
    _description = "Result to Correct"

    if not TYPE_CHECKING:
        # The request being raised.
        raise_id = fields.Many2one(MODEL_CHANGE_REQUEST_RAISE, required=True, ondelete="cascade")
        # The result that may be corrected.
        result_id = fields.Many2one(MODEL_TEST_RESULT, required=True, ondelete="cascade")
        # Whether the person chose to correct the result.
        selected = fields.Boolean(string="Correct")
        # The lab code of the result's sample.
        sample_code = fields.Char(string="Sample", compute="_compute_result_details", compute_sudo=True)
        # The result's parameter.
        parameter_name = fields.Char(string="Parameter", compute="_compute_result_details", compute_sudo=True)
        # What to change in this result; the details of the request apply when this is empty.
        change = fields.Char(string="What to Change")
        # The result as printed on the report.
        value_text = fields.Char(string="Result", compute="_compute_result_details", compute_sudo=True)
        # The department testing the result, whose people may correct it.
        corrector_department_id = fields.Many2one(
            MODEL_DEPARTMENT, compute="_compute_result_details", compute_sudo=True
        )
        # The person chosen in the dialog to correct the result, among the department's people.
        corrector_choice_id = fields.Many2one(MODEL_CHANGE_REQUEST_CORRECTOR, string="Corrector", ondelete="set null")
        # Who corrects the result once its request is approved; empty leaves it in the department's queue.
        corrector_id = fields.Many2one(
            MODEL_PERSON, string="Corrector Person", compute="_compute_corrector", store=True, readonly=False
        )

    @api.depends("corrector_choice_id")
    def _compute_corrector(self):
        for line in self:
            line.corrector_id = line.corrector_choice_id.person_id

    @api.depends("result_id")
    def _compute_result_details(self):
        for line in self:
            result = line.result_id
            line.sample_code = result.sample_id.code
            line.parameter_name = result.parameter_id.name
            line.value_text = result.measurement_display
            line.corrector_department_id = result.sample_test_id._testing_department()
