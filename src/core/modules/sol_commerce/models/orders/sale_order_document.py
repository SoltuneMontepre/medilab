from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_date, formatLang

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_QUOTATION,
    QUOTATION_CENTERED_COLUMNS,
    QUOTATION_COLUMN_WEIGHTS,
    QUOTATION_RIGHT_COLUMNS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_SALE_ORDER, MODEL_SALE_ORDER_LINE
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.model_lookup import record_as
from odoo.addons.sol_laboratory.services.report_docx import CENTER, RIGHT, paragraph, table

if TYPE_CHECKING:
    from medilab_model_types import Model_sale_order as SaleOrderBase
else:
    SaleOrderBase = object

# A bilingual quotation shows each text in Vietnamese and English.
SIDE_BY_SIDE = " / "
# What joins the lines of an order line's description on the one line a table cell prints.
DESCRIPTION_SEPARATOR = " – "


# Đơn Hàng: the quotation of an order prints from the laboratory's quotation template.
class SaleOrderDocument(models.Model, SaleOrderBase):
    _inherit = MODEL_SALE_ORDER

    def _quotation_template_language(self):
        """The template language of the customer's quotations: Vietnamese for a Vietnamese contact, else English."""
        self.ensure_one()
        return "vi" if (self.partner_id.lang or "").startswith("vi") else "en"

    def _quotation_template_version(self):
        """The template version the quotation prints from: the available one of the contact's language, else a
        bilingual one; empty when the laboratory has neither."""
        self.ensure_one()
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(
            DOCUMENT_QUOTATION, [self._quotation_template_language(), "bilingual"]
        )

    def _quotation_pdf(self, version):
        """The quotation filled into the template version and converted to PDF."""
        self.ensure_one()
        version = version.sudo()
        langs = PRINT_LANGS[version.language]
        docx = report_docx.fill(
            version._docx().content_id._read_bytes(), self._quotation_binding_values(langs), leave_out_empty=True
        )
        content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(docx)
        return self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(content, f"{self.name}.docx")

    @api.model
    def _quotation_labels_in(self, langs):
        """The headings of a quotation, side by side in the languages."""

        def labels(env):
            return {
                "title": env._("Quotation"),
                "number": env._("Quotation No."),
                "date": env._("Quotation Date"),
                "validity": env._("Valid Until"),
                "customer": env._("Customer"),
                "contact": env._("Contact"),
                "address": env._("Address"),
                "tax_id": env._("Tax ID"),
                "salesperson": env._("Salesperson"),
                "lines": env._("Quoted Parameters and Packages"),
                "no": env._("No."),
                "sample_type": env._("Sample Type"),
                "item": env._("Parameter or package"),
                "quantity": env._("Quantity"),
                "unit_price": env._("Unit Price"),
                "discount": env._("Disc.%"),
                "taxes": env._("Taxes"),
                "amount": env._("Amount"),
                "untaxed": env._("Untaxed Amount"),
                "tax": env._("Tax Amount"),
                "total": env._("Total"),
                "payment": env._("Payment details"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]}

    def _quotation_binding_values(self, langs):
        """What the quotation's bindings print, by binding name, in the languages of its template."""
        self.ensure_one()
        order = self.sudo().with_context(lang=langs[0])
        env = order.env
        partner = order.partner_id
        company = partner.commercial_partner_id
        address = (line.strip() for line in partner._display_address(without_name=True).splitlines())
        return {
            "quotation_number": self.env.context.get("quotation_code") or order.quotation_code or order.name,
            "quotation_date": format_date(env, order.date_order) if order.date_order else "",
            "validity_date": format_date(env, order.validity_date) if order.validity_date else "",
            "customer_name": company.name or "",
            "customer_contact": partner.name if partner != company else "",
            "customer_address": ", ".join(filter(None, address)),
            "customer_tax_id": company.vat or "",
            "salesperson": order.user_id.name or "",
            "amount_untaxed": order._quotation_money(order.amount_untaxed),
            "amount_tax": order._quotation_money(order.amount_tax),
            "amount_total": order._quotation_money(order.amount_total),
            "lines": order._quotation_line_blocks(order._quotation_lines(langs), self._quotation_labels_in(langs)),
            "payment_details": [paragraph(_bank_account(bank)) for bank in order.company_id.partner_id.bank_ids],
        }

    def _quotation_money(self, amount):
        return formatLang(self.env, amount, currency_obj=self.currency_id)

    def _quotation_lines(self, langs):
        """The lines the customer is quoted, each with what its row prints. A section or a note prints its text
        alone, and the down payments of a confirmed order are left out."""
        rows = []
        lines = record_as(self._get_order_lines_to_report(), self.env[MODEL_SALE_ORDER_LINE])
        for line in lines.filtered(lambda line: not line.is_downpayment):
            item = _side_by_side(_description(line.with_context(lang=lang)) for lang in langs)
            if line.display_type:
                rows.append({"item": item, "heading": True})
                continue
            rows.append(
                {
                    "sample_type": _side_by_side(
                        line.with_context(lang=lang).sample_type_id.name or "" for lang in langs
                    ),
                    "item": item,
                    "quantity": formatLang(self.env, line.product_uom_qty, digits=_quantity_digits(line)),
                    "unit_price": formatLang(self.env, line.price_unit, digits=self.currency_id.decimal_places),
                    "discount": formatLang(self.env, line.discount, digits=_discount_digits(line))
                    if line.discount
                    else "",
                    "taxes": ", ".join(tax.invoice_label or tax.name or "" for tax in line.tax_ids),
                    "amount": self._quotation_money(line.price_subtotal),
                }
            )
        return rows

    @api.model
    def _quotation_line_blocks(self, rows, labels):
        """The table of the lines binding. The discount column prints only when a line has a discount."""
        discounted = any(row.get("discount") for row in rows)
        columns = [column for column in QUOTATION_COLUMN_WEIGHTS if column != "discount" or discounted]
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
            CENTER if column in QUOTATION_CENTERED_COLUMNS else RIGHT if column in QUOTATION_RIGHT_COLUMNS else None
            for column in columns
        ]
        return [
            table(
                [labels[column] for column in columns],
                cells,
                widths=[QUOTATION_COLUMN_WEIGHTS[column] for column in columns],
                aligns=aligns,
            )
        ]

    @api.model
    def _example_quotation_values(self, langs):
        """Example values a quotation template's preview prints, in the template's languages."""
        example = self.with_context(lang=langs[0]).env
        currency = self.env.company.currency_id
        today = fields.Date.context_today(self)

        def money(amount):
            return formatLang(example, amount, currency_obj=currency)

        rows = [
            {
                "sample_type": example._("Bottled drinking water"),
                "item": "Lead (Pb)",
                "quantity": "2",
                "unit_price": formatLang(example, 250000, digits=currency.decimal_places),
                "discount": "",
                "taxes": "10%",
                "amount": money(500000),
            },
            {
                "sample_type": example._("Bottled drinking water"),
                "item": "pH",
                "quantity": "2",
                "unit_price": formatLang(example, 100000, digits=currency.decimal_places),
                "discount": "",
                "taxes": "10%",
                "amount": money(200000),
            },
        ]
        return {
            "quotation_number": "0001 26/BG",
            "quotation_date": format_date(example, today),
            "validity_date": format_date(example, today),
            "customer_name": example._("Example Customer Co., Ltd."),
            "customer_contact": example._("Example contact"),
            "customer_address": example._("12 Nguyen Hue, District 1, Ho Chi Minh City"),
            "customer_tax_id": "0312345678",
            "salesperson": example._("Example salesperson"),
            "amount_untaxed": money(700000),
            "amount_tax": money(70000),
            "amount_total": money(770000),
            "lines": self._quotation_line_blocks(rows, self._quotation_labels_in(langs)),
            "payment_details": [paragraph(example._("Example Bank 0123456789 – Example Laboratory"))],
        }


def _side_by_side(texts):
    return SIDE_BY_SIDE.join(dict.fromkeys(text for text in texts if text))


def _description(line):
    """The line's label, which ends with its description, on one line."""
    texts = (line.label or line.name or "").splitlines()
    return DESCRIPTION_SEPARATOR.join(dict.fromkeys(text.strip() for text in texts if text.strip()))


def _bank_account(bank):
    account = " ".join(filter(None, [bank.bank_name, bank.account_number]))
    return f"{account} – {bank.holder_name}" if bank.holder_name else account


def _quantity_digits(line):
    return 0 if float(line.product_uom_qty).is_integer() else 2


def _discount_digits(line):
    return 0 if float(line.discount).is_integer() else 2
