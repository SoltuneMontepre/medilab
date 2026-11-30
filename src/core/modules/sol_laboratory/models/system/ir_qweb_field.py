from typing import TYPE_CHECKING

from odoo import api, models

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_QWEB_FIELD_DATE, MODEL_IR_QWEB_FIELD_DATETIME
from odoo.addons.sol_laboratory.services.date_formats import day_month_format

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_qweb_field_date as IrQwebFieldDateBase
    from medilab_model_types import Model_ir_qweb_field_datetime as IrQwebFieldDatetimeBase
else:
    IrQwebFieldDateBase = IrQwebFieldDatetimeBase = object


# Hiển Thị Ngày
class IrQwebFieldDate(models.AbstractModel, IrQwebFieldDateBase):
    _inherit = MODEL_IR_QWEB_FIELD_DATE

    @api.model
    def value_to_html(self, value, options):
        """``without_year`` shows the day and month in the order of the language's date format."""
        if options.get("without_year"):
            options = {**options, "format": day_month_format(self.env)}
        return super().value_to_html(value, options)


# Hiển Thị Ngày Giờ
class IrQwebFieldDatetime(models.AbstractModel, IrQwebFieldDatetimeBase):
    _inherit = MODEL_IR_QWEB_FIELD_DATETIME

    @api.model
    def value_to_html(self, value, options):
        """Times show hours and minutes, as in the web client, unless a template gives its own pattern or asks for
        the seconds with ``hide_seconds: False``."""
        if "format" not in options:
            options = {"hide_seconds": True, **options}
        return super().value_to_html(value, options)
