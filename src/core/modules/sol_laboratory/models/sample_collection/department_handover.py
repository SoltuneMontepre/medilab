from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
)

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
        # The departments that test every selected sample, which are the ones offered.
        department_ids = fields.Many2many(MODEL_DEPARTMENT, compute="_compute_department_ids")
        # The department the samples are handed over to.
        department_id = fields.Many2one(
            MODEL_DEPARTMENT, string="Department", required=True, domain="[('id', 'in', department_ids)]"
        )

    @api.depends("sample_ids")
    def _compute_department_ids(self):
        for wizard in self:
            departments = None
            for sample in wizard.sample_ids.sudo():
                tested = sample._test_departments()
                departments = tested if departments is None else departments & tested
            wizard.department_ids = departments or self.env[MODEL_DEPARTMENT]

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        if self.env.context.get("active_model") == MODEL_SAMPLE and "sample_ids" in fields_list:
            values["sample_ids"] = [fields.Command.set(self.env.context.get("active_ids") or [])]
            if "department_id" in fields_list and not values.get("department_id"):
                departments = self.new({"sample_ids": values["sample_ids"]}).department_ids
                if len(departments) == 1:
                    values["department_id"] = departments.id
        return values

    def action_confirm(self):
        self.ensure_one()
        self.env[MODEL_SAMPLE_HANDOVER].hand_over(self.sample_ids.ids, self.department_id.id)
        return {"type": "ir.actions.act_window_close"}
