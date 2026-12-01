from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_date, formatLang

from odoo.addons.sol_commerce.constants.document_templates import (
    DOCUMENT_RECONCILIATION_DAY,
    RECONCILIATION_COLUMN_WEIGHTS,
    RECONCILIATION_RIGHT_COLUMNS,
)
from odoo.addons.sol_commerce.constants.models import MODEL_RECONCILIATION_DAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_docx import CENTER, RIGHT, table

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_reconciliation_day as ReconciliationDayBase
else:
    ReconciliationDayBase = object

# A bilingual document shows each text in Vietnamese and English.
SIDE_BY_SIDE = " / "


# Ngày Đối Soát: the day prints from the laboratory's reconciliation day template.
class ReconciliationDayDocument(models.Model, ReconciliationDayBase):
    _inherit = MODEL_RECONCILIATION_DAY

    def _template_version(self):
        """The template version the day prints from: the available one of the language of who prints it, Vietnamese or
        else English, or else a bilingual one; empty when the laboratory has neither."""
        lang = self.env.lang or ""
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(
            DOCUMENT_RECONCILIATION_DAY, ["vi" if lang.startswith("vi") else "en", "bilingual"]
        )

    def _template_pdf(self, version):
        """The day filled into the template version and converted to PDF."""
        self.ensure_one()
        version = version.sudo()
        values = self._template_binding_values(PRINT_LANGS[version.language])
        docx = report_docx.fill(version._docx().content_id._read_bytes(), values, leave_out_empty=True)
        content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(docx)
        return self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(content, f"reconciliation-{self.day}.docx")

    @api.model
    def _template_labels_in(self, langs):
        """The headings of a reconciliation day, side by side in the languages."""

        def labels(env):
            return {
                "title": env._("Reconciliation"),
                "day": env._("Day"),
                "status": env._("Status"),
                "transactions": env._("Transactions"),
                "no": env._("No."),
                "reference": env._("Bank reference"),
                "transfer": env._("Transfer"),
                "payment": env._("Payment"),
                "invoice": env._("Invoice"),
                "note": env._("Note"),
                "transfer_total": env._("Transfer total"),
                "payment_total": env._("Payment total"),
                "difference": env._("Difference"),
                "missing": env._("Missing payment"),
                "over": env._("Overpayment"),
                "after_lock": env._("Recorded after lock"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]}

    def _template_binding_values(self, langs):
        """What the day's bindings print, by binding name, in the languages of its template."""
        self.ensure_one()
        day = self.with_context(lang=langs[0])
        env = day.env
        labels = self._template_labels_in(langs)
        statuses = [
            dict(day._fields["status"]._description_selection(day.with_context(lang=lang).env)) for lang in langs
        ]

        def money(amount):
            return formatLang(env, amount, currency_obj=day.currency_id)

        rows = []
        for transaction in day.transaction_ids:
            notes = [
                labels["missing"] if transaction.state == "done" and not transaction.payment_id else "",
                labels["over"] if transaction.payos_settlement == "over" else "",
                labels["after_lock"] if transaction.recorded_after_lock else "",
            ]
            rows.append(
                {
                    "reference": transaction.payos_bank_reference or "",
                    "transfer": money(transaction.amount),
                    "payment": money(transaction.payment_id.amount or 0),
                    "invoice": ", ".join(invoice.name or "" for invoice in transaction.invoice_ids),
                    "note": ", ".join(filter(None, notes)),
                }
            )
        return {
            "day": format_date(env, day.day),
            "status": _side_by_side(names.get(day.status or "", "") for names in statuses),
            "transfer_total": money(day.transfer_total),
            "payment_total": money(day.payment_total),
            "difference_total": money(day.difference_total),
            "transactions": self._template_transaction_blocks(rows, labels),
        }

    @api.model
    def _template_transaction_blocks(self, rows, labels):
        """The numbered table of the transactions binding."""
        columns = list(RECONCILIATION_COLUMN_WEIGHTS)
        aligns = [
            CENTER if column == "no" else RIGHT if column in RECONCILIATION_RIGHT_COLUMNS else None
            for column in columns
        ]
        return [
            table(
                [labels[column] for column in columns],
                [[str(number), *(row[column] for column in columns[1:])] for number, row in enumerate(rows, start=1)],
                widths=[RECONCILIATION_COLUMN_WEIGHTS[column] for column in columns],
                aligns=aligns,
            )
        ]

    @api.model
    def _example_template_values(self, langs):
        """Example values a reconciliation day template's preview prints, in the template's languages."""
        example = self.with_context(lang=langs[0]).env
        currency = self.env.company.currency_id
        labels = self._template_labels_in(langs)
        statuses = [
            dict(self._fields["status"]._description_selection(self.with_context(lang=lang).env)) for lang in langs
        ]

        def money(amount):
            return formatLang(example, amount, currency_obj=currency)

        rows = [
            {
                "reference": "FT26334000001",
                "transfer": money(770000),
                "payment": money(770000),
                "invoice": "INV/2026/00001",
                "note": "",
            },
            {
                "reference": "FT26334000002",
                "transfer": money(550000),
                "payment": money(0),
                "invoice": "",
                "note": labels["missing"],
            },
        ]
        return {
            "day": format_date(example, fields.Date.context_today(self)),
            "status": _side_by_side(names.get("open", "") for names in statuses),
            "transfer_total": money(1320000),
            "payment_total": money(770000),
            "difference_total": money(550000),
            "transactions": self._template_transaction_blocks(rows, labels),
        }


def _side_by_side(texts):
    return SIDE_BY_SIDE.join(dict.fromkeys(text for text in texts if text))
