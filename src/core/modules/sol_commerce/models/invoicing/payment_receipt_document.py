import logging
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date, formatLang

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_PAYMENT_RECEIPT,
    RECEIPT_COLUMN_WEIGHTS,
    RECEIPT_RIGHT_COLUMNS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_PAYMENT
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import laboratory_bucket, report_docx
from odoo.addons.sol_laboratory.services.report_docx import CENTER, RIGHT, table

if TYPE_CHECKING:
    from medilab_model_types import Model_account_payment as AccountPaymentBase
else:
    AccountPaymentBase = object

_logger = logging.getLogger(__name__)

# A bilingual receipt shows each text in Vietnamese and English.
SIDE_BY_SIDE = " / "


# Phiếu thu: the receipt prints from the laboratory's payment receipt template.
class PaymentReceiptDocument(models.Model, AccountPaymentBase):
    _inherit = MODEL_ACCOUNT_PAYMENT

    def _receipt_template_version(self):
        """The template version the receipt prints from: the available one of the customer's language, Vietnamese or
        else English, or else a bilingual one; empty when the laboratory has neither."""
        self.ensure_one()
        lang = self.sudo().partner_id.lang or ""
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(
            DOCUMENT_PAYMENT_RECEIPT, ["vi" if lang.startswith("vi") else "en", "bilingual"]
        )

    def _receipt_template_pdf(self, version):
        """The receipt filled into the template version and converted to PDF, or None while ONLYOFFICE or the files
        storage does not answer: a receipt is sent as soon as a payment is confirmed, also by the payment gateway, so
        it then prints with the built-in layout."""
        self.ensure_one()
        version = version.sudo()
        try:
            values = self._receipt_binding_values(PRINT_LANGS[version.language])
            docx = report_docx.fill(version._docx().content_id._read_bytes(), values, leave_out_empty=True)
            content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(docx)
            return self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(content, "receipt.docx")
        except (UserError, laboratory_bucket.BucketUnavailable):
            _logger.warning(
                "Payment receipt %s prints with the built-in layout: its template could not be converted.", self.id
            )
            return None

    @api.model
    def _receipt_labels_in(self, langs):
        """The headings of a payment receipt, side by side in the languages."""

        def labels(env):
            return {
                "title": env._("Payment Receipt"),
                "number": env._("Receipt No."),
                "date": env._("Payment Date"),
                "customer": env._("Customer"),
                "address": env._("Address"),
                "method": env._("Payment Method"),
                "memo": env._("Memo"),
                "amount": env._("Payment Amount"),
                "invoices": env._("Invoices Paid"),
                "no": env._("No."),
                "invoice_date": env._("Invoice Date"),
                "invoice": env._("Invoice Number"),
                "invoice_amount": env._("Invoice Amount"),
                "due": env._("Amount Due"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]}

    def _receipt_binding_values(self, langs):
        """What the receipt's bindings print, by binding name, in the languages of its template."""
        self.ensure_one()
        payment = self.sudo().with_context(lang=langs[0])
        env = payment.env
        partner = payment.partner_id
        address = (line.strip() for line in partner._display_address(without_name=True).splitlines())
        methods = [
            dict(payment._fields["method"]._description_selection(payment.with_context(lang=lang).env))
            for lang in langs
        ]
        rows = [
            {
                "invoice_date": format_date(env, invoice.invoice_date) if invoice.invoice_date else "",
                "invoice": invoice.name or "",
                "invoice_amount": formatLang(env, invoice.amount_total, currency_obj=invoice.currency_id),
                "due": formatLang(env, invoice.amount_residual, currency_obj=invoice.currency_id),
            }
            for invoice in payment.reconciled_invoice_ids
        ]
        return {
            "receipt_number": payment.name or "",
            "payment_date": format_date(env, payment.date) if payment.date else "",
            "customer_name": partner.commercial_partner_id.name or "",
            "customer_address": ", ".join(filter(None, address)),
            "payment_method": _side_by_side(names.get(payment.method or "", "") for names in methods)
            or payment.payment_method_line_id.name
            or "",
            "memo": payment.memo or "",
            "amount": formatLang(env, payment.amount, currency_obj=payment.currency_id),
            "invoices": self._receipt_invoice_blocks(rows, self._receipt_labels_in(langs)),
        }

    @api.model
    def _receipt_invoice_blocks(self, rows, labels):
        """The numbered table of the invoices binding."""
        columns = list(RECEIPT_COLUMN_WEIGHTS)
        aligns = [
            CENTER if column == "no" else RIGHT if column in RECEIPT_RIGHT_COLUMNS else None for column in columns
        ]
        return [
            table(
                [labels[column] for column in columns],
                [[str(number), *(row[column] for column in columns[1:])] for number, row in enumerate(rows, start=1)],
                widths=[RECEIPT_COLUMN_WEIGHTS[column] for column in columns],
                aligns=aligns,
            )
        ]

    @api.model
    def _example_receipt_values(self, langs):
        """Example values a payment receipt template's preview prints, in the template's languages."""
        example = self.with_context(lang=langs[0]).env
        currency = self.env.company.currency_id
        today = format_date(example, fields.Date.context_today(self))
        methods = [
            dict(self._fields["method"]._description_selection(self.with_context(lang=lang).env)) for lang in langs
        ]
        rows = [
            {
                "invoice_date": today,
                "invoice": "INV/2026/00001",
                "invoice_amount": formatLang(example, 770000, currency_obj=currency),
                "due": formatLang(example, 0, currency_obj=currency),
            }
        ]
        return {
            "receipt_number": "PBNK1/2026/00001",
            "payment_date": today,
            "customer_name": example._("Example Customer Co., Ltd."),
            "customer_address": example._("12 Nguyen Hue, District 1, Ho Chi Minh City"),
            "payment_method": _side_by_side(names.get("bank_transfer", "") for names in methods),
            "memo": "INV/2026/00001",
            "amount": formatLang(example, 770000, currency_obj=currency),
            "invoices": self._receipt_invoice_blocks(rows, self._receipt_labels_in(langs)),
        }


def _side_by_side(texts):
    return SIDE_BY_SIDE.join(dict.fromkeys(text for text in texts if text))
