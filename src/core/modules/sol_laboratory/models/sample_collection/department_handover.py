from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_list

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
)
from odoo.addons.sol_laboratory.constants.xml_ids import DEPARTMENT_HANDOVER_ACTION

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_department_handover as DepartmentHandoverBase
else:
    DepartmentHandoverBase = object


# Bàn Giao Tới Phòng Ban: the samples sample delivery staff select on the web and the department they hand them to.
class DepartmentHandover(models.TransientModel, DepartmentHandoverBase):
    _name = MODEL_DEPARTMENT_HANDOVER
    _description = "Hand Over to a Department"

    if not TYPE_CHECKING:
        # The labelled, received samples handed over.
        sample_ids = fields.Many2many(MODEL_SAMPLE, string="Samples", required=True)
        # The departments that test every selected sample and have none of them yet, which are the ones offered.
        department_ids = fields.Many2many(
            MODEL_DEPARTMENT, string="Available Departments", compute="_compute_department_ids"
        )
        # The department the samples are handed over to; filled in when only one is offered.
        department_id = fields.Many2one(
            MODEL_DEPARTMENT,
            string="Department",
            required=True,
            domain="[('id', 'in', department_ids)]",
            compute="_compute_department_id",
            store=True,
            readonly=False,
            precompute=True,
        )

    @api.depends("sample_ids")
    def _compute_department_ids(self):
        for wizard in self:
            departments = None
            for sample in wizard.sample_ids:
                remaining = sample._departments_to_hand_over()
                departments = remaining if departments is None else departments & remaining
            wizard.department_ids = departments or self.env[MODEL_DEPARTMENT]

    @api.depends("sample_ids")
    def _compute_department_id(self):
        for wizard in self:
            if len(wizard.department_ids) == 1:
                wizard.department_id = wizard.department_ids
            elif wizard.department_id not in wizard.department_ids:
                wizard.department_id = False

    @api.model
    def _open_for(self, samples):
        """The handover of the samples selected on the web to a department, refused before a department is chosen
        when a sample has no department left to hand it over to, or the samples have none left in common."""
        finished = samples.filtered(lambda sample: not sample._departments_to_hand_over())
        if finished:
            raise UserError(
                self.env._("No department is left to hand %s over to.", format_list(self.env, finished.mapped("code")))
            )
        unlabelled = samples.filtered(lambda sample: not sample.sudo().label_printed_at)
        if unlabelled:
            raise UserError(
                self.env._(
                    "Print the label of %s before handing it over.", format_list(self.env, unlabelled.mapped("code"))
                )
            )
        if not self.new({"sample_ids": [fields.Command.set(samples.ids)]}).department_ids:
            raise UserError(
                self.env._(
                    "%(samples)s have no department left in common to hand them over to. Hand them over in groups: %(groups)s.",
                    samples=format_list(self.env, samples.mapped("code")),
                    groups="; ".join(
                        "%s → %s"
                        % (
                            sample.code,
                            format_list(self.env, sample._departments_to_hand_over().mapped("name")),
                        )
                        for sample in samples
                    ),
                )
            )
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
        self.ensure_one()
        self.env[MODEL_SAMPLE_HANDOVER].hand_over(self.sample_ids.ids, self.department_id.id)
        return {"type": "ir.actions.act_window_close"}
