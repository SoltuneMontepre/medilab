from typing import TYPE_CHECKING

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
)
from odoo.addons.sol_laboratory.constants.xml_ids import DEPARTMENT_HANDOVER_ACTION, SAMPLE_LABEL_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_department_handover as DepartmentHandoverBase
else:
    DepartmentHandoverBase = object


# Bàn Giao Tới Phòng Ban: the samples sample delivery staff select on the web and the departments they hand them to.
class DepartmentHandover(models.TransientModel, DepartmentHandoverBase):
    _name = MODEL_DEPARTMENT_HANDOVER
    _description = "Hand Over to a Department"

    if not TYPE_CHECKING:
        # The received samples handed over.
        sample_ids = fields.Many2many(MODEL_SAMPLE, string="Samples", required=True)
        # The departments that test a selected sample and do not have it yet, which are the ones offered.
        available_department_ids = fields.Many2many(
            MODEL_DEPARTMENT, string="Available Departments", compute="_compute_available_department_ids"
        )
        # The departments the samples are handed over to; each gets the selected samples it tests.
        department_ids = fields.Many2many(
            MODEL_DEPARTMENT,
            string="Departments",
            domain="[('id', 'in', available_department_ids)]",
            compute="_compute_department_ids",
            store=True,
            readonly=False,
            precompute=True,
        )
        # The steps the hand over takes, shown before confirming.
        steps = fields.Html(compute="_compute_steps", sanitize=False)

    @api.depends("sample_ids")
    def _compute_available_department_ids(self):
        for wizard in self:
            wizard.available_department_ids = wizard._remaining_departments()

    def _remaining_departments(self):
        """The departments that test a selected sample and have no handover of it yet."""
        self.ensure_one()
        departments = self.env[MODEL_DEPARTMENT]
        for sample in self.sample_ids:
            departments |= sample._departments_to_hand_over()
        return departments

    @api.depends("sample_ids")
    def _compute_department_ids(self):
        for wizard in self:
            wizard.department_ids = wizard._remaining_departments()

    def _handover_plan(self):
        """The samples each chosen department receives: those it tests and has none of yet."""
        self.ensure_one()
        return {
            department: self.sample_ids.filtered(lambda sample: department in sample._departments_to_hand_over())
            for department in self.department_ids
        }

    @api.depends("sample_ids", "department_ids")
    def _compute_steps(self):
        for wizard in self:
            unlabelled = wizard.sample_ids.filtered(lambda sample: not sample.sudo().label_printed_at)
            items = []
            if unlabelled:
                items.append(
                    Markup("<li>%s <strong>%s</strong></li>")
                    % (
                        wizard.env._("Print the labels of"),
                        format_list(wizard.env, unlabelled.mapped("code")),
                    )
                )
            for department, samples in wizard._handover_plan().items():
                items.append(
                    Markup("<li>%s <strong>%s</strong>: %s</li>")
                    % (
                        wizard.env._("Hand over to"),
                        department.display_name,
                        format_list(wizard.env, samples.mapped("code")),
                    )
                )
            wizard.steps = Markup("<ol class='mb-0'>%s</ol>") % Markup("").join(items)

    @api.model
    def _open_for(self, samples):
        """The handover of the samples selected on the web, refused when a sample has no department left or its label cannot be printed yet."""
        finished = samples.filtered(lambda sample: not sample._departments_to_hand_over())
        if finished:
            raise UserError(
                self.env._("No department is left to hand %s over to.", format_list(self.env, finished.mapped("code")))
            )
        samples.filtered(lambda sample: not sample.sudo().label_printed_at)._samples_for_labels()
        action = self.env["ir.actions.act_window"]._for_xml_id(DEPARTMENT_HANDOVER_ACTION)
        action["context"] = {"active_model": MODEL_SAMPLE, "active_ids": samples.ids}
        return action

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get("active_model") == MODEL_SAMPLE and "sample_ids" in fields_list:
            values["sample_ids"] = [fields.Command.set(self.env.context.get("active_ids") or [])]
        return values

    def action_confirm(self):
        """Print the labels not printed yet, hand each department its samples, and return the labels to print."""
        self.ensure_one()
        plan = self._handover_plan()
        if not plan:
            raise UserError(self.env._("Choose the departments to hand the samples over to."))
        unlabelled = self.sample_ids.filtered(lambda sample: not sample.sudo().label_printed_at)
        unlabelled._samples_for_labels()._mark_labels_printed()
        for department, samples in plan.items():
            self.env[MODEL_SAMPLE_HANDOVER].hand_over(samples.ids, department.id)
        if not unlabelled:
            return {"type": "ir.actions.act_window_close"}
        report = self.env.ref(SAMPLE_LABEL_REPORT).report_action(unlabelled)
        report["close_on_report_download"] = True
        return report
