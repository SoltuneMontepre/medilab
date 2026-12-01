import io
import logging
from unittest.mock import patch

from reportlab.pdfgen import canvas

from odoo import fields

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_INVOICE,
    DOCUMENT_PAYMENT_RECEIPT,
    DOCUMENT_QUOTATION,
    DOCUMENT_RECONCILIATION_DAY,
)
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ACTIONS_REPORT,
    MODEL_LABORATORY_EDITING_SESSION,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.constants.report_templates import (
    AVAILABLE,
    DOCUMENT_HANDOVER_RECORD,
    DOCUMENT_SUBCONTRACT_DISPATCH,
    DOCUMENT_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.services import laboratory_bucket

_logger = logging.getLogger(__name__)

# The demo templates: their document, name, language and how many versions each has; all but the last version are
# archived and the last is available, and the templates named in DRAFTS also have a draft version after it.
TEMPLATES = (
    ("bilingual", DOCUMENT_TEST_REPORT, "Phiếu kết quả nước uống song ngữ", "bilingual", 2),
    ("vietnamese", DOCUMENT_TEST_REPORT, "Phiếu kết quả thử nghiệm", "vi", 1),
    ("english", DOCUMENT_TEST_REPORT, "Test report", "en", 1),
    ("quotation_vietnamese", DOCUMENT_QUOTATION, "Bảng chào giá", "vi", 1),
    ("quotation_english", DOCUMENT_QUOTATION, "Quotation", "en", 1),
    ("handover_vietnamese", DOCUMENT_HANDOVER_RECORD, "Biên bản giao nhận mẫu", "vi", 1),
    ("handover_english", DOCUMENT_HANDOVER_RECORD, "Handover record", "en", 1),
    ("dispatch_vietnamese", DOCUMENT_SUBCONTRACT_DISPATCH, "Phiếu gửi thầu phụ", "vi", 1),
    ("dispatch_english", DOCUMENT_SUBCONTRACT_DISPATCH, "Subcontract dispatch", "en", 1),
    ("reconciliation_vietnamese", DOCUMENT_RECONCILIATION_DAY, "Đối soát ngày", "vi", 1),
    ("reconciliation_english", DOCUMENT_RECONCILIATION_DAY, "Reconciliation day", "en", 1),
    ("receipt_vietnamese", DOCUMENT_PAYMENT_RECEIPT, "Phiếu thu", "vi", 1),
    ("receipt_english", DOCUMENT_PAYMENT_RECEIPT, "Payment receipt", "en", 1),
    ("invoice_vietnamese", DOCUMENT_INVOICE, "Hóa đơn", "vi", 1),
    ("invoice_english", DOCUMENT_INVOICE, "Invoice", "en", 1),
)
DRAFTS = ("bilingual",)


def seed_report_templates(env):
    """A bilingual test report template with an archived first version, an available second one and a draft third
    one, and Vietnamese and English templates with an available version each."""
    _seed_templates(env, DOCUMENT_TEST_REPORT)


def seed_document_templates(env):
    """Vietnamese and English templates of the quotation, of the handover record, of the subcontract dispatch, of the
    reconciliation day, of the payment receipt and of the invoice, with an available version each. They are seeded once the demo's quotations are sent and its handover records
    signed: ONLYOFFICE does not run while the demo installs, so nothing could print from them."""
    _seed_templates(env, DOCUMENT_QUOTATION)
    _seed_templates(env, DOCUMENT_HANDOVER_RECORD)
    _seed_templates(env, DOCUMENT_SUBCONTRACT_DISPATCH)
    _seed_templates(env, DOCUMENT_RECONCILIATION_DAY)
    _seed_templates(env, DOCUMENT_PAYMENT_RECEIPT)
    _seed_templates(env, DOCUMENT_INVOICE)


def _seed_templates(env, seeded_type):
    """The demo templates of the document type. A template already seeded is left as it is."""
    if not laboratory_bucket.is_ready():
        _logger.warning("The laboratory files bucket does not answer: the demo report templates are not seeded.")
        return
    administrator = env.ref("sol_demo.demo_res_users_administrator")
    xml_ids = []
    for key, document_type, name, language, count in TEMPLATES:
        if document_type != seeded_type or env.ref(f"sol_demo.demo_report_template_{key}", raise_if_not_found=False):
            continue
        template = (
            env[MODEL_REPORT_TEMPLATE]
            .with_user(administrator)
            .create({"name": name, "document_type": document_type, "language": language})
        )
        xml_ids.append((f"demo_report_template_{key}", template))
        for number in range(1, count + 1):
            version = template.version_ids.filtered(lambda version, number=number: version.number == number)
            # ONLYOFFICE does not run while the demo installs, so the versions are made available without a preview.
            version.sudo().write(
                {
                    "state": AVAILABLE,
                    "docx_version_id": template.file_id.current_version_id.id,
                    "made_available_at": fields.Datetime.now(),
                }
            )
            xml_ids.append((f"demo_report_template_version_{key}_{number}", version))
            if number < count or key in DRAFTS:
                version.with_user(administrator).action_new_draft()
            if number < count:
                version.with_user(administrator).action_archive()
        if key in DRAFTS:
            xml_ids.append((f"demo_report_template_version_{key}_{count + 1}", template._draft_version()))

    env["ir.model.data"]._update_xmlids(
        [{"xml_id": f"sol_demo.{xml_id}", "record": record, "noupdate": True} for xml_id, record in xml_ids]
    )


def report_templates_seeded(env):
    """True when the demo templates exist, which they do only when the laboratory files bucket answered."""
    return bool(env.ref("sol_demo.demo_report_template_bilingual", raise_if_not_found=False))


def prepare_report(env, report):
    """Prepare the report's PDF for the lab head's review from its template version and return it. ONLYOFFICE does not
    run while the demo installs, so the report's print, without its draft mark, stands in for the PDF it would
    convert. It prints when the conversion would run, once the report number is reserved."""
    report_type = type(report)

    def converted(*_args, **_kwargs):
        with patch.object(report_type, "_digital_signing_draft", return_value=False):
            return _report_pdf(env, report)

    sessions = type(env[MODEL_LABORATORY_EDITING_SESSION])
    with (
        patch(f"{report_type._prepare_pdf.__module__}.is_editing_service_configured", return_value=True),
        patch.object(sessions, "_check_editing_available", return_value=None),
        patch.object(type(env[MODEL_TEST_REPORT_CANDIDATE]), "_convert", side_effect=converted),
    ):
        return report._prepare_pdf()


def _report_pdf(env, report):
    content, report_type = env[MODEL_IR_ACTIONS_REPORT]._render_qweb_pdf(TEST_REPORT_REPORT, report.ids)
    if report_type == "pdf":
        return content
    # Tests render reports as HTML, so a page with only the box of the report's signatures stands in for the PDF.
    stream = io.BytesIO()
    page = canvas.Canvas(stream, pagesize=(595, 842))
    page.setFont("Helvetica", 2)
    page.drawString(60, 300, report._signature_box_marker())
    page.save()
    return stream.getvalue()
