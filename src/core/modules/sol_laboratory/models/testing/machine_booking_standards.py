from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingStandardsBase
else:
    MachineBookingStandardsBase = object


# Lịch Đặt Máy: the standards of the booked test.
class MachineBookingStandards(models.Model, MachineBookingStandardsBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # The method, accreditation, regulation limit, LOD and LOQ of the booked test, with their warnings.
        standards_html = fields.Html(string="Standards", compute="_compute_standards_html", sanitize=False)

    @api.depends_context("lang")
    @api.depends("sample_test_id", "method_id")
    def _compute_standards_html(self):
        # A tester reads their bookings without reading every field of the test; only its standards are shown.
        for booking in self:
            test = booking.sudo().sample_test_id
            booking.standards_html = test._standards_markup(test._standards()) if test else False
