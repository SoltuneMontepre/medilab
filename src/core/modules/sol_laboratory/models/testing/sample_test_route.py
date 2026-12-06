from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_ROUTE,
    MODEL_TEST_PARAMETER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test_route as SampleTestRouteBase
else:
    SampleTestRouteBase = object


# Chuyển Phép Thử: the Lab Head chooses the way of testing, and so the department, of a test that has no way of its own.
class SampleTestRoute(models.TransientModel, SampleTestRouteBase):
    _name = MODEL_SAMPLE_TEST_ROUTE
    _description = "Route Test"

    if not TYPE_CHECKING:
        # The test to route.
        test_id = fields.Many2one(MODEL_SAMPLE_TEST, string="Test", required=True, readonly=True, ondelete="cascade")
        # The parameter of the test.
        parameter_id = fields.Many2one(MODEL_TEST_PARAMETER, related="test_id.parameter_id")
        # The in-house ways of testing of the parameter that apply to the sample's type.
        available_method_ids = fields.Many2many(MODEL_PARAMETER_METHOD, compute="_compute_available_method_ids")
        # The way the test takes, whose department tests it.
        parameter_method_id = fields.Many2one(
            MODEL_PARAMETER_METHOD,
            string="Way of Testing",
            required=True,
            domain="[('id', 'in', available_method_ids)]",
        )
        # The department of that way.
        department_id = fields.Many2one(related="parameter_method_id.department_id")

    @api.depends("test_id")
    def _compute_available_method_ids(self):
        for route in self:
            test = route.test_id.sudo()
            ways = (
                self.env[MODEL_PARAMETER_METHOD]
                .sudo()
                .search([("parameter_id", "=", test.parameter_id.id), ("department_id", "!=", False)])
            )
            route.available_method_ids = ways.filtered(
                lambda way: bool(way._applicability(test.sample_id.sample_type_id))
            )

    @api.model
    def _check_routing(self):
        if not self.env.su and "all" not in self.env[MODEL_MACHINE_BOOKING]._user_scopes("edit"):
            raise AccessError(self.env._("Only the Lab Head routes a test."))

    def action_confirm(self):
        self.ensure_one()
        self._check_routing()
        test = self.test_id.sudo()
        if test.sample_id._department_by_test()[test]:
            raise UserError(self.env._("%s already has a department.", test.display_name))
        test.parameter_method_id = self.parameter_method_id
        handovers = (
            self.env[MODEL_SAMPLE_HANDOVER]
            .sudo()
            .search(
                [
                    ("sample_id", "=", test.sample_id.id),
                    ("department_id", "=", self.department_id.id),
                    ("received_at", "!=", False),
                ]
            )
        )
        handovers._queue_testing()
        return {"type": "ir.actions.act_window_close"}
