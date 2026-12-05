from typing import TYPE_CHECKING

from odoo import fields, models

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_RESULT_READER_GROUP

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_machine_booking as MachineBookingResultBase
else:
    MachineBookingResultBase = object


# Lịch Đặt Máy: a booking links to the results measured in it.
class MachineBookingResult(models.Model, MachineBookingResultBase):
    _inherit = MODEL_MACHINE_BOOKING

    if not TYPE_CHECKING:
        # Results measured in the booking, replaced ones included.
        result_ids = fields.One2many(
            MODEL_TEST_RESULT, "booking_id", string="Results", readonly=True, groups=TEST_RESULT_READER_GROUP
        )
