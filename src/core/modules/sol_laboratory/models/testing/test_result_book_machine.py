from datetime import datetime, time, timedelta
from typing import TYPE_CHECKING

import pytz
from markupsafe import Markup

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
        starts_at = fields.Datetime(string="Measurement Start")
        # The condition of the sample and of the chosen machine, as shown to the tester before booking.
        condition_html = fields.Html(compute="_compute_condition_html", sanitize=False)
        # The free starts of the chosen machine on each of the last days, for the slot picker.
        slot_data = fields.Json(compute="_compute_slot_data")
        # True when the chosen machine is free at the chosen start.
        slot_free = fields.Boolean(compute="_compute_slot_free")

    @api.depends("result_id", "machine_id")
    def _compute_condition_html(self):
        for wizard in self:
            sample = wizard.result_id.sudo().sample_id
            rows = [
                (
                    self.env._("Sample"),
                    dict(sample._fields["condition"]._description_selection(self.env)).get(sample.condition or "", "-"),
                )
            ]
            if sample.condition_note:
                rows.append((self.env._("Sample note"), sample.condition_note))
            machine = wizard.machine_id.sudo()
            if machine:
                rows += [
                    (
                        self.env._("Machine status"),
                        dict(machine._fields["status"]._description_selection(self.env)).get(machine.status or "", "-"),
                    ),
                    (self.env._("Next calibration"), str(machine.next_calibration_date or "-")),
                    (self.env._("Next maintenance"), str(machine.next_maintenance_date or "-")),
                ]
            wizard.condition_html = Markup("").join(
                Markup("<div><span class='text-muted'>{}</span> {}</div>").format(label, value) for label, value in rows
            )

    @api.depends("result_id", "machine_id")
    def _compute_slot_data(self):
        """The starts, on the half hours of 07:00 to 18:00 in the user's time zone of the last seven days and not after
        now, at which the chosen machine is free."""
        zone = pytz.timezone(self.env.user.tz or "UTC")
        now = fields.Datetime.now()
        for wizard in self:
            result = wizard.result_id
            link = result._machine_links().filtered(lambda link: link.machine_id == wizard.machine_id)[:1]
            days = []
            if link:
                today = pytz.utc.localize(now).astimezone(zone).date()
                for offset in range(6, -1, -1):
                    day = today - timedelta(days=offset)
                    slots = []
                    for minutes in range(7 * 60, 18 * 60, 30):
                        local = zone.localize(datetime.combine(day, time()) + timedelta(minutes=minutes))
                        start = local.astimezone(pytz.utc).replace(tzinfo=None)
                        if start <= now and result._machine_free_at(link, start):
                            slots.append({"start": fields.Datetime.to_string(start), "label": local.strftime("%H:%M")})
                    days.append({"date": day.isoformat(), "slots": slots})
            wizard.slot_data = {"days": days}

    @api.depends("result_id", "machine_id", "starts_at")
    def _compute_slot_free(self):
        for wizard in self:
            link = wizard.result_id._machine_links().filtered(lambda link: link.machine_id == wizard.machine_id)[:1]
            wizard.slot_free = bool(
                link and wizard.starts_at and wizard.result_id._machine_free_at(link, wizard.starts_at)
            )

    def action_book(self):
        self.ensure_one()
        self.result_id._book_machine(self.machine_id, self.starts_at)
        return {"type": "ir.actions.act_window_close"}
