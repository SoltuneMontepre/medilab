from typing import TYPE_CHECKING

from markupsafe import Markup, escape

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_TEST_RESULT,
    MODEL_TEST_RESULT_BOOK_MACHINE,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_result_book_machine as TestResultBookMachineBase
else:
    TestResultBookMachineBase = object


# Đặt Máy Cho Kết Quả Thử Nghiệm
class TestResultBookMachine(models.TransientModel, TestResultBookMachineBase):
    _name = MODEL_TEST_RESULT_BOOK_MACHINE
    _description = "Book a Machine for a Test Result"

    if not TYPE_CHECKING:
        # The draft result the machine is booked for.
        result_id = fields.Many2one(MODEL_TEST_RESULT, required=True, ondelete="cascade")
        # The machines the tester may choose from.
        available_machine_ids = fields.Many2many(related="result_id.available_machine_ids")
        # The machine chosen.
        machine_id = fields.Many2one(MODEL_MACHINE, domain="[('id', 'in', available_machine_ids)]")
        # When the measurement on the machine started; the booking runs from it for the duration of the method.
        starts_at = fields.Datetime(string="Measurement Start", required=True, default=fields.Datetime.now)
        # The condition of the sample and of the chosen machine, as shown to the tester before booking.
        condition_html = fields.Html(compute="_compute_condition_html", sanitize=False)
        # Whether the chosen machine is free at the chosen start, and the next free starts when it is not.
        slot_html = fields.Html(compute="_compute_slot_html", sanitize=False)
        # True when the chosen machine is free at the chosen start.
        slot_free = fields.Boolean(compute="_compute_slot_html")

    @api.model
    def default_get(self, field_names):
        values = super().default_get(field_names)
        result = self.env[MODEL_TEST_RESULT].browse(self.env.context.get("default_result_id"))
        if result:
            values["starts_at"] = result.started_at or result.entered_at
        return values

    @api.depends("result_id", "machine_id")
    def _compute_condition_html(self):
        for wizard in self:
            sample = wizard.result_id.sudo().sample_id
            rows = [(self.env._("Sample"), dict(sample._fields["condition"].selection).get(sample.condition, "-"))]
            if sample.condition_note:
                rows.append((self.env._("Sample note"), sample.condition_note))
            machine = wizard.machine_id.sudo()
            if machine:
                rows += [
                    (self.env._("Machine status"), dict(machine._fields["status"].selection).get(machine.status, "-")),
                    (self.env._("Next calibration"), str(machine.next_calibration_date or "-")),
                    (self.env._("Next maintenance"), str(machine.next_maintenance_date or "-")),
                ]
            wizard.condition_html = Markup("").join(
                Markup("<div><span class='text-muted'>{}</span> {}</div>").format(label, value)
                for label, value in rows
            )

    @api.depends("result_id", "machine_id", "starts_at")
    def _compute_slot_html(self):
        for wizard in self:
            result = wizard.result_id
            link = result._machine_links().filtered(lambda link: link.machine_id == wizard.machine_id)[:1]
            wizard.slot_free = bool(link and wizard.starts_at and result._machine_free_at(link, wizard.starts_at))
            if not link or not wizard.starts_at or wizard.slot_free:
                wizard.slot_html = (
                    Markup("<span class='text-success'>{}</span>").format(self.env._("Free at this start."))
                    if wizard.slot_free
                    else False
                )
                continue
            reason = self.env["medilab.machine.booking"].sudo()._machine_refusal(
                link.machine_id, *result._measurement_interval(link, wizard.starts_at)
            ) or self.env._("The machine has another booking then.")
            starts = result._free_slot_starts(link)
            wizard.slot_html = Markup("<span class='text-danger'>{}</span> {}").format(
                reason,
                self.env._("Free starts: %s", ", ".join(fields.Datetime.to_string(start)[:16] for start in starts))
                if starts
                else self.env._("No free start in the next two weeks."),
            )

    def action_book(self):
        self.ensure_one()
        self.result_id._book_machine(self.machine_id, self.starts_at)
        return {"type": "ir.actions.act_window_close"}
