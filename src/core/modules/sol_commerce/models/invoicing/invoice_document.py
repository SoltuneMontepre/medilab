import logging
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date, formatLang

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_INVOICE,
    INVOICE_CENTERED_COLUMNS,
    INVOICE_COLUMN_WEIGHTS,
    INVOICE_RIGHT_COLUMNS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_ACCOUNT_MOVE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import laboratory_bucket, report_docx
from odoo.addons.sol_laboratory.services.report_docx import CENTER, RIGHT, paragraph, table

if TYPE_CHECKING:
    from medilab_model_types import Model_account_move as AccountMoveBase
else:
    AccountMoveBase = object

_logger = logging.getLogger(__name__)

# A bilingual invoice shows each text in Vietnamese and English.
SIDE_BY_SIDE = " / "
# What joins the lines of an invoice line's description on the one line a table cell prints.
DESCRIPTION_SEPARATOR = " – "


# Hóa đơn: a laboratory invoice prints from the laboratory's invoice template.
class InvoiceDocument(models.Model, AccountMoveBase):
    _inherit = MODEL_ACCOUNT_MOVE

    def _invoice_template_version(self):
        """The template version the invoice prints from: the available one of the customer's language, Vietnamese or
        else English, or else a bilingual one; empty when the laboratory has neither."""
        self.ensure_one()
        lang = self.sudo().partner_id.lang or ""
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(
            DOCUMENT_INVOICE, ["vi" if lang.startswith("vi") else "en", "bilingual"]
        )

    def _invoice_template_pdf(self, version):
        """The invoice filled into the template version and converted to PDF, or None while ONLYOFFICE or the files
        storage does not answer: an invoice is posted and sent when a payment is verified, also by the payment gateway,
        so it then prints with the built-in layout."""
        self.ensure_one()
        version = version.sudo()
        try:
            values = self._invoice_binding_values(PRINT_LANGS[version.language])
            docx = report_docx.fill(version._docx().content_id._read_bytes(), values, leave_out_empty=True)
            content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(docx)
            return self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(content, "invoice.docx")
        except (UserError, laboratory_bucket.BucketUnavailable):
            _logger.warning("Invoice %s prints with the built-in layout: its template could not be converted.", self.id)
            return None

    @api.model
    def _invoice_labels_in(self, langs):
        """The headings of an invoice, side by side in the languages."""

        def labels(env):
            return {
                "title": env._("Invoice"),
                "number": env._("Invoice No."),
                "kind": env._("Invoice Kind"),
                "date": env._("Invoice Date"),
                "due_date": env._("Due Date"),
                "order": env._("Order"),
                "customer": env._("Customer"),
                "address": env._("Address"),
                "tax_id": env._("Tax ID"),
                "lines": env._("Invoiced Parameters and Packages"),
                "no": env._("No."),
                "item": env._("Parameter or package"),
                "quantity": env._("Quantity"),
                "unit_price": env._("Unit Price"),
                "taxes": env._("Taxes"),
                "amount": env._("Amount"),
                "untaxed": env._("Untaxed Amount"),
                "total": env._("Total"),
                "paid": env._("Paid"),
                "owed": env._("Amount owed"),
                "words": env._("Amount in Words"),
                "payment": env._("Payment details"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]}

    def _invoice_binding_values(self, langs):
        """What the invoice's bindings print, by binding name, in the languages of its template."""
        self.ensure_one()
        move = self.sudo().with_context(lang=langs[0])
        env = move.env
        partner = move.partner_id
        company = partner.commercial_partner_id
        # The party Sales confirmed for the invoice, which replaces the customer's details.
        party = move.invoice_party_id
        address = (line.strip() for line in partner._display_address(without_name=True).splitlines())
        kinds = [
            dict(move._fields["invoice_kind"]._description_selection(move.with_context(lang=lang).env))
            for lang in langs
        ]

        def money(amount):
            return formatLang(env, amount, currency_obj=move.currency_id)

        rows = []
        for line in move.invoice_line_ids.sorted(lambda item: (item.sequence, item.id)):
            item = _side_by_side(_description(line.with_context(lang=lang)) for lang in langs)
            if line.display_type != "product":
                rows.append({"item": item, "heading": True})
                continue
            rows.append(
                {
                    "item": item,
                    "quantity": formatLang(env, line.quantity, digits=0 if float(line.quantity).is_integer() else 2),
                    "unit_price": formatLang(env, line.price_unit, digits=move.currency_id.decimal_places),
                    "taxes": ", ".join(tax.invoice_label or tax.name or "" for tax in line.tax_ids),
                    "amount": money(line.price_subtotal),
                }
            )
        owed = move.invoice_kind in ("advance", "final")
        return {
            "invoice_number": move.name or "",
            "invoice_kind": _side_by_side(names.get(move.invoice_kind or "", "") for names in kinds),
            "invoice_date": format_date(env, move.invoice_date) if move.invoice_date else "",
            "due_date": format_date(env, move.invoice_date_due) if move.invoice_date_due else "",
            "order_number": move.order_id.name or "",
            "customer_name": (party.name if party else company.name) or "",
            "customer_address": party._one_line_address() if party else ", ".join(filter(None, address)),
            "customer_tax_id": (party.vat if party else company.vat) or "",
            "amount_untaxed": money(move.amount_untaxed),
            "amount_total": money(move.amount_total),
            "amount_paid": money(move._report_paid_amount()),
            "amount_owed": money(move.amount_owed) if owed else "",
            "amount_in_words": move.amount_total_words or "",
            "lines": self._invoice_line_blocks(rows, self._invoice_labels_in(langs)),
            "taxes": [paragraph(f"{name}: {money(amount)}", align=RIGHT) for name, amount in _tax_amounts(move)],
            "payment_details": [paragraph(_bank_account(bank)) for bank in move.company_id.partner_id.bank_ids],
        }

    @api.model
    def _invoice_line_blocks(self, rows, labels):
        """The table of the lines binding. A section or a note prints its text alone and takes no number."""
        columns = list(INVOICE_COLUMN_WEIGHTS)
        cells, number = [], 0
        for row in rows:
            if not row.get("heading"):
                number += 1
            cells.append(
                [
                    str(number) if column == "no" and not row.get("heading") else row.get(column, "")
                    for column in columns
                ]
            )
        aligns = [
            CENTER if column in INVOICE_CENTERED_COLUMNS else RIGHT if column in INVOICE_RIGHT_COLUMNS else None
            for column in columns
        ]
        return [
            table(
                [labels[column] for column in columns],
                cells,
                widths=[INVOICE_COLUMN_WEIGHTS[column] for column in columns],
                aligns=aligns,
            )
        ]

    @api.model
    def _example_invoice_values(self, langs):
        """Example values an invoice template's preview prints, in the template's languages."""
        example = self.with_context(lang=langs[0]).env
        currency = self.env.company.currency_id
        today = format_date(example, fields.Date.context_today(self))
        kinds = [
            dict(self._fields["invoice_kind"]._description_selection(self.with_context(lang=lang).env))
            for lang in langs
        ]

        def money(amount):
            return formatLang(example, amount, currency_obj=currency)

        rows = [
            {
                "item": "Lead (Pb)",
                "quantity": "2",
                "unit_price": formatLang(example, 250000, digits=currency.decimal_places),
                "taxes": "10%",
                "amount": money(500000),
            },
            {
                "item": "pH",
                "quantity": "2",
                "unit_price": formatLang(example, 100000, digits=currency.decimal_places),
                "taxes": "10%",
                "amount": money(200000),
            },
        ]
        return {
            "invoice_number": "INV/2026/00001",
            "invoice_kind": _side_by_side(names.get("final", "") for names in kinds),
            "invoice_date": today,
            "due_date": today,
            "order_number": "S00001",
            "customer_name": example._("Example Customer Co., Ltd."),
            "customer_address": example._("12 Nguyen Hue, District 1, Ho Chi Minh City"),
            "customer_tax_id": "0312345678",
            "amount_untaxed": money(700000),
            "amount_total": money(770000),
            "amount_paid": money(385000),
            "amount_owed": money(385000),
            "amount_in_words": example._("Seven hundred and seventy thousand dong"),
            "lines": self._invoice_line_blocks(rows, self._invoice_labels_in(langs)),
            "taxes": [paragraph(f"VAT 10%: {money(70000)}", align=RIGHT)],
            "payment_details": [paragraph(example._("Example Bank 0123456789 – Example Laboratory"))],
        }


def _side_by_side(texts):
    return SIDE_BY_SIDE.join(dict.fromkeys(text for text in texts if text))


def _description(line):
    """The line's description on one line, or its product when it has none."""
    texts = (line.name or line.product_id.display_name or "").splitlines()
    return DESCRIPTION_SEPARATOR.join(dict.fromkeys(text.strip() for text in texts if text.strip()))


def _tax_amounts(move):
    """The tax the invoice collects, one positive amount per tax line."""
    return [
        (line.name, abs(line.amount_currency or line.balance))
        for line in move.line_ids.filtered(lambda item: item.display_type == "tax")
    ]


def _bank_account(bank):
    account = " ".join(filter(None, [bank.bank_name, bank.account_number]))
    return f"{account} – {bank.holder_name}" if bank.holder_name else account
