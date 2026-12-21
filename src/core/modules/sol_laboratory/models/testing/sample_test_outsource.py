from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_OUTSOURCE,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test_outsource as SampleTestOutsourceBase
else:
    SampleTestOutsourceBase = object


# Gửi Thầu Phụ Chỉ Tiêu Của Mẫu
class SampleTestOutsource(models.TransientModel, SampleTestOutsourceBase):
    _name = MODEL_SAMPLE_TEST_OUTSOURCE
    _description = "Outsource a Sample Test"

    if not TYPE_CHECKING:
        # The sample test sent to a subcontractor.
        sample_test_id = fields.Many2one(MODEL_SAMPLE_TEST, required=True, ondelete="cascade")
        # Additional sample tests outsourced together with sample_test_id.
        extra_sample_test_ids = fields.Many2many(MODEL_SAMPLE_TEST, string="Additional Tests")
        # True when outsourcing more than one test in this dialog.
        is_bulk = fields.Boolean(compute="_compute_is_bulk")
        # Total number of tests outsourced in this dialog.
        bulk_count = fields.Integer(compute="_compute_is_bulk")
        # One editable row per test so each test shows its sample, parameter, method, and subcontractor.
        line_ids = fields.One2many(
            "medilab.sample.test.outsource.line",
            "wizard_id",
            string="Tests",
            compute="_compute_line_ids",
            store=True,
            readonly=False,
            precompute=True,
        )
        # True when the outsourced test moves to another subcontractor after no dispatch holds it any more.
        moving = fields.Boolean(related="sample_test_id.can_move_subcontractor")
        # True when the scheduler suggests outsourcing the test; otherwise it is outsourced straight away.
        outsourcing_suggested = fields.Boolean(related="sample_test_id.outsourcing_suggested")
        # The subcontracted ways of testing it can go through: the accepted way only, when the customer accepted one.
        outsourcing_method_ids = fields.Many2many(related="sample_test_id.outsourcing_method_ids")
        # The way of testing it is sent through; the first way it can go through by default.
        parameter_method_id = fields.Many2one(
            MODEL_PARAMETER_METHOD,
            string="Way of Testing",
            required=True,
            ondelete="cascade",
            compute="_compute_parameter_method_id",
            store=True,
            readonly=False,
            domain="[('id', 'in', outsourcing_method_ids)]",
        )
        # Why the test is outsourced straight away, without an outsourcing suggestion.
        reason = fields.Text()

    @api.depends("sample_test_id")
    def _compute_parameter_method_id(self):
        for wizard in self:
            wizard.parameter_method_id = wizard.sample_test_id.outsourcing_method_ids[:1]

    @api.depends("sample_test_id", "extra_sample_test_ids")
    def _compute_is_bulk(self):
        for wizard in self:
            total = len(wizard.sample_test_id | wizard.extra_sample_test_ids)
            wizard.bulk_count = total
            wizard.is_bulk = total > 1

    @api.depends("sample_test_id", "extra_sample_test_ids")
    def _compute_line_ids(self):
        for wizard in self:
            tests = wizard.sample_test_id | wizard.extra_sample_test_ids
            lines = [Command.clear()]
            for test in tests:
                origin = test._origin or test
                way = origin.outsourcing_method_ids[:1]
                if not way:
                    continue
                lines.append(
                    Command.create(
                        {
                            "sample_test_id": origin.id,
                            "parameter_method_id": way.id,
                        }
                    )
                )
            wizard.line_ids = lines

    @api.onchange("parameter_method_id")
    def _onchange_parameter_method_id(self):
        for line in self.line_ids:
            if self.parameter_method_id in line.outsourcing_method_ids:
                line.parameter_method_id = self.parameter_method_id

    def action_outsource(self):
        self.ensure_one()
        # A test without a suggestion needs the reason; a reason given is never dropped.
        dispatches = self.env["medilab.subcontract.dispatch"]
        if self.is_bulk and self.line_ids:
            pairs = [
                (line.sample_test_id._origin or line.sample_test_id, line.parameter_method_id)
                for line in self.line_ids
                if line.sample_test_id
            ]
        elif not self.is_bulk:
            pairs = [(self.sample_test_id, self.parameter_method_id)]
        else:
            tests = self.sample_test_id | self.extra_sample_test_ids
            pairs = [
                (
                    test,
                    self.parameter_method_id
                    if self.parameter_method_id in test.outsourcing_method_ids
                    else test.outsourcing_method_ids[:1],
                )
                for test in tests
            ]
        for test, way in pairs:
            if not way:
                continue
            if test.can_move_subcontractor:
                dispatches |= test._move_to_subcontractor(way)
            elif self.reason or not test.outsourcing_suggested:
                dispatches |= test._outsource_now(way, self.reason)
            else:
                dispatches |= test._accept_outsourcing(way)
        if len(dispatches) == 1:
            return {
                "type": "ir.actions.act_window",
                "res_model": dispatches._name,
                "res_id": dispatches.id,
                "views": [(False, "form")],
            }
        return {
            "type": "ir.actions.act_window",
            "res_model": dispatches._name,
            "view_mode": "list,form",
            "domain": [("id", "in", dispatches.ids)],
        }


# Dòng Gửi Thầu Phụ: one test row mapping sample, parameter, method, and subcontractor.
class SampleTestOutsourceLine(models.TransientModel):
    _name = "medilab.sample.test.outsource.line"
    _description = "Outsource Sample Test Line"

    # The outsource dialog owning this line.
    wizard_id = fields.Many2one(MODEL_SAMPLE_TEST_OUTSOURCE, required=True, ondelete="cascade")
    # The sample test being outsourced.
    sample_test_id = fields.Many2one(MODEL_SAMPLE_TEST, string="Sample Test", required=True, ondelete="cascade")
    # Compact sample code.
    sample_code = fields.Char(related="sample_test_id.sample_id.code", string="Sample", readonly=True)
    # The parameter tested.
    parameter_id = fields.Many2one(related="sample_test_id.parameter_id", string="Parameter", readonly=True)
    # Allowed subcontracted ways of testing for this test.
    outsourcing_method_ids = fields.Many2many(related="sample_test_id.outsourcing_method_ids")
    # The chosen subcontracted way of testing for this row.
    parameter_method_id = fields.Many2one(
        MODEL_PARAMETER_METHOD,
        string="Way of Testing",
        required=True,
        ondelete="cascade",
        domain="[('id', 'in', outsourcing_method_ids)]",
    )
    # The testing method of the chosen way.
    method_id = fields.Many2one(related="parameter_method_id.method_id", string="Method", readonly=True)
    # The subcontractor receiving this test.
    subcontractor_id = fields.Many2one(related="parameter_method_id.subcontractor_id", string="Subcontractor", readonly=True)
    # Current status of the sample test.
    status = fields.Selection(related="sample_test_id.status", readonly=True)
