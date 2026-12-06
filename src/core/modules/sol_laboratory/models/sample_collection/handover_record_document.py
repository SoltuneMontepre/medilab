import logging
from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_datetime

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_HANDOVER_RECORD,
    MODEL_HANDOVER_RECORD_SAMPLE,
    MODEL_LABORATORY_CONTENT,
    MODEL_REPORT_TEMPLATE,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.constants.report_templates import (
    DOCUMENT_HANDOVER_RECORD,
    HANDOVER_CENTERED_COLUMNS,
    HANDOVER_COLUMN_WEIGHTS,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import laboratory_bucket, report_docx
from odoo.addons.sol_laboratory.services.report_docx import CENTER, signatures, table

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_handover_record as HandoverRecordBase
else:
    HandoverRecordBase = object

_logger = logging.getLogger(__name__)

# A bilingual record shows each text in Vietnamese and English.
SIDE_BY_SIDE = " / "


# Biên Bản Giao Nhận Mẫu: the record prints from the laboratory's handover record template.
class HandoverRecordDocument(models.Model, HandoverRecordBase):
    _inherit = MODEL_HANDOVER_RECORD

    def _template_version(self):
        """The template version the record prints from: the available one of the customer's language, Vietnamese or
        else English, or else a bilingual one; empty when the laboratory has neither."""
        self.ensure_one()
        lang = self.sudo().request_id.customer_id.lang or ""
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(
            DOCUMENT_HANDOVER_RECORD, ["vi" if lang.startswith("vi") else "en", "bilingual"]
        )

    def _template_pdf(self, version):
        """The record filled into the template version and converted to PDF, or None while ONLYOFFICE or the files
        storage does not answer: a customer signs in the field, so the record then prints with the built-in layout."""
        self.ensure_one()
        version = version.sudo()
        try:
            values = self._template_binding_values(PRINT_LANGS[version.language])
            docx = report_docx.fill(version._docx().content_id._read_bytes(), values, leave_out_empty=True)
            content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(docx)
            return self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(content, f"{self.code}.docx")
        except (UserError, laboratory_bucket.BucketUnavailable):
            _logger.warning(
                "Handover record %s prints with the built-in layout: its template could not be converted.", self.code
            )
            return None

    @api.model
    def _template_labels_in(self, langs):
        """The headings of a handover record, side by side in the languages."""

        def labels(env):
            return {
                "title": env._("Handover Record"),
                "number": env._("Record No."),
                "request": env._("Test Request"),
                "handed_over_at": env._("Handed Over At"),
                "handed_over_by": env._("Handed Over By"),
                "received_by": env._("Received By"),
                "samples": env._("Samples"),
                "signatures": env._("Signatures"),
                "no": env._("No."),
                "sample": env._("Sample"),
                "expected": env._("Expected Samples"),
                "actual": env._("Actual Samples"),
                "amount": env._("Amount"),
                "excess": env._("Excess Material"),
                "condition": env._("Condition"),
                "note": env._("Note"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]}

    def _template_binding_values(self, langs):
        """What the record's bindings print, by binding name, in the languages of its template."""
        self.ensure_one()
        record = self.sudo().with_context(lang=langs[0])
        labels = self._template_labels_in(langs)
        conditions = [
            dict(
                self.env[MODEL_HANDOVER_RECORD_SAMPLE]
                ._fields["condition"]
                ._description_selection(record.with_context(lang=lang).env)
            )
            for lang in langs
        ]
        rows = [
            {
                "sample": line.sample_id.code or "",
                "expected": str(line.expected_count) if line.expected_count else "",
                "actual": str(line.actual_count),
                "amount": line.quantity or "",
                "excess": line.excess_material or "",
                "condition": _side_by_side(names.get(line.condition or "", "") for names in conditions),
                "note": " ".join((line.condition_note or "").split()),
            }
            for line in record.sample_ids.filtered("condition")
        ]
        signature = bytes(record.signature_attachment_id.raw or b"") if record.signature_attachment_id else b""
        return {
            "record_number": record.code or "",
            "request_code": record.request_id.code or "",
            "handed_over_at": format_datetime(
                record.env, record.handed_over_at, tz=record.env.company.tz or "UTC", lang_code=langs[0]
            ),
            "handed_over_by": record.handed_over_by_name or "",
            "received_by": record.received_by_id.name or "",
            "samples": self._template_sample_blocks(rows, labels),
            "signatures": [
                signatures(
                    [
                        (labels["handed_over_by"], record.handed_over_by_name or "", signature),
                        (labels["received_by"], record.received_by_id.name or ""),
                    ]
                )
            ],
        }

    @api.model
    def _template_sample_blocks(self, rows, labels):
        """The numbered table of the samples binding."""
        columns = list(HANDOVER_COLUMN_WEIGHTS)
        return [
            table(
                [labels[column] for column in columns],
                [[str(number), *(row[column] for column in columns[1:])] for number, row in enumerate(rows, start=1)],
                widths=[HANDOVER_COLUMN_WEIGHTS[column] for column in columns],
                aligns=[CENTER if column in HANDOVER_CENTERED_COLUMNS else None for column in columns],
            )
        ]

    @api.model
    def _example_template_values(self, langs):
        """Example values a handover record template's preview prints, in the template's languages."""
        example = self.with_context(lang=langs[0]).env
        labels = self._template_labels_in(langs)
        contact = example._("Example contact")
        staff = example._("Example sample delivery staff")
        rows = [
            {
                "sample": "PTN.26.01.0001",
                "expected": "2",
                "actual": "2",
                "amount": example._("2 bottles of 500 mL"),
                "excess": "",
                "condition": example._("Good"),
                "note": "",
            }
        ]
        return {
            "record_number": "BBGN.2026.0001",
            "request_code": "YC.26.01.0001",
            "handed_over_at": format_datetime(
                example, fields.Datetime.now(), tz=self.env.company.tz or "UTC", lang_code=langs[0]
            ),
            "handed_over_by": contact,
            "received_by": staff,
            "samples": self._template_sample_blocks(rows, labels),
            "signatures": [signatures([(labels["handed_over_by"], contact), (labels["received_by"], staff)])],
        }


def _side_by_side(texts):
    return SIDE_BY_SIDE.join(dict.fromkeys(text for text in texts if text))
