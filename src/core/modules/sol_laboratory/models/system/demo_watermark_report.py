import io
from typing import TYPE_CHECKING

from odoo import models

from odoo.addons.sol_laboratory.constants.models import MODEL_IR_ACTIONS_REPORT

if TYPE_CHECKING:
    from medilab_model_types import Model_ir_actions_report as IrActionsReportBase
else:
    IrActionsReportBase = object

# Labels print without the watermark: it would cover their codes, and a label is no document. The container labels
# are Inventory's, which Laboratory does not depend on, so they are named by their templates.
UNWATERMARKED_REPORTS = frozenset(
    {
        "sol_laboratory.report_sample_label",
        "sol_inventory.report_container_label",
        "sol_inventory.report_container_label_small",
    }
)


# Báo Cáo In: on demo data, every PDF a report renders carries the demo watermark, before it is stored as the report's
# attachment or digitally signed.
class DemoWatermarkReport(models.Model, IrActionsReportBase):
    _inherit = MODEL_IR_ACTIONS_REPORT

    # Every render of a PDF report passes here, Odoo's own invoice sending included, after the overrides that collect
    # its streams and before the report's attachments are created from them.
    def _pre_render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        streams, report_type = super()._pre_render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
        # Without a PDF engine, or in tests, the report renders HTML.
        if report_type != "pdf" or not isinstance(streams, dict):
            return streams, report_type
        company = self.env.company
        if not company.sudo().demo_watermark or self._get_report(report_ref).report_name in UNWATERMARKED_REPORTS:
            return streams, report_type
        for stream_data in streams.values():
            stream = stream_data.get("stream")
            if not stream:
                continue
            pdf = stream.getvalue()
            stamped = company._demo_watermarked(pdf)
            if stamped is not pdf:
                stream.close()
                stream_data["stream"] = io.BytesIO(stamped)
        return streams, report_type
