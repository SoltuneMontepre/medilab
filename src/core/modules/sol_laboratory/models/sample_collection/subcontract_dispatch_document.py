from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.tools import format_date

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_CONTENT,
    MODEL_REPORT_TEMPLATE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_TEST_REPORT_CANDIDATE,
)
from odoo.addons.sol_laboratory.constants.report_templates import (
    DISPATCH_CENTERED_COLUMNS,
    DISPATCH_COLUMN_WEIGHTS,
    DOCUMENT_SUBCONTRACT_DISPATCH,
)
from odoo.addons.sol_laboratory.models.testing.test_report import PRINT_LANGS
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.report_docx import CENTER, table

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_subcontract_dispatch as SubcontractDispatchBase
else:
    SubcontractDispatchBase = object

# A bilingual dispatch shows each text in Vietnamese and English.
SIDE_BY_SIDE = " / "


# Phiếu Gửi Thầu Phụ: the dispatch prints from the laboratory's subcontract dispatch template. It never prints the
# customer, the order or prices.
class SubcontractDispatchDocument(models.Model, SubcontractDispatchBase):
    _inherit = MODEL_SUBCONTRACT_DISPATCH

    def _template_version(self):
        """The template version the dispatch prints from: the available one of the language of who prints it,
        Vietnamese or else English, or else a bilingual one; empty when the laboratory has neither."""
        lang = self.env.lang or ""
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(
            DOCUMENT_SUBCONTRACT_DISPATCH, ["vi" if lang.startswith("vi") else "en", "bilingual"]
        )

    def _template_pdf(self, version):
        """The dispatch filled into the template version and converted to PDF."""
        self.ensure_one()
        version = version.sudo()
        values = self._template_binding_values(PRINT_LANGS[version.language])
        docx = report_docx.fill(version._docx().content_id._read_bytes(), values, leave_out_empty=True)
        content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(docx)
        return self.env[MODEL_TEST_REPORT_CANDIDATE]._convert(content, f"{self.code}.docx")

    @api.model
    def _template_labels_in(self, langs):
        """The headings of a subcontract dispatch, side by side in the languages."""

        def labels(env):
            return {
                "title": env._("Subcontract Dispatch"),
                "number": env._("Dispatch No."),
                "subcontractor": env._("Subcontractor"),
                "contact": env._("Contact Person"),
                "sent": env._("Date Sent"),
                "expected": env._("Results Expected"),
                "carrier": env._("Carrier"),
                "tests": env._("Tests Sent"),
                "no": env._("No."),
                "lab_code": env._("Lab Code"),
                "sample_type": env._("Sample Type"),
                "parameter": env._("Parameter"),
                "method": env._("Method"),
                "due": env._("Due Date"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]}

    def _template_binding_values(self, langs):
        """What the dispatch's bindings print, by binding name, in the languages of its template."""
        self.ensure_one()
        dispatch = self.sudo().with_context(lang=langs[0])
        env = dispatch.env
        service = ", ".join(text for text in (dispatch.delivery_service or "", dispatch.tracking_number or "") if text)
        rows = [
            {
                "lab_code": test.sample_id.code or "",
                "sample_type": _side_by_side(
                    test.with_context(lang=lang).sample_id.sample_type_id.name or "" for lang in langs
                ),
                "parameter": _side_by_side(test.with_context(lang=lang).parameter_id.name or "" for lang in langs),
                "method": test.parameter_method_id.method_id.code or "",
                "due": format_date(env, test.due_date) if test.due_date else "",
            }
            for test in dispatch.sample_test_ids
        ]
        return {
            "dispatch_number": dispatch.code or "",
            "subcontractor": dispatch.subcontractor_id.name or "",
            "contact_person": dispatch.subcontractor_id.contact_person_id.name or "",
            "sent_date": format_date(env, dispatch.sent_date) if dispatch.sent_date else "",
            "expected_date": format_date(env, dispatch.expected_date) if dispatch.expected_date else "",
            "carrier": " – ".join(text for text in (dispatch.courier_id.name or "", service) if text),
            "tests": self._template_test_blocks(rows, self._template_labels_in(langs)),
        }

    @api.model
    def _template_test_blocks(self, rows, labels):
        """The numbered table of the tests binding."""
        columns = list(DISPATCH_COLUMN_WEIGHTS)
        return [
            table(
                [labels[column] for column in columns],
                [[str(number), *(row[column] for column in columns[1:])] for number, row in enumerate(rows, start=1)],
                widths=[DISPATCH_COLUMN_WEIGHTS[column] for column in columns],
                aligns=[CENTER if column in DISPATCH_CENTERED_COLUMNS else None for column in columns],
            )
        ]

    @api.model
    def _example_template_values(self, langs):
        """Example values a subcontract dispatch template's preview prints, in the template's languages."""
        example = self.with_context(lang=langs[0]).env
        today = format_date(example, fields.Date.context_today(self))
        staff = example._("Example sample delivery staff")
        rows = [
            {
                "lab_code": "PTN.26.01.0001",
                "sample_type": example._("Bottled drinking water"),
                "parameter": "Lead (Pb)",
                "method": "SMEWW 3113B",
                "due": today,
            }
        ]
        return {
            "dispatch_number": "PGTP.2026.0001",
            "subcontractor": example._("Example Subcontractor Co., Ltd."),
            "contact_person": example._("Example contact"),
            "sent_date": today,
            "expected_date": today,
            "carrier": staff,
            "tests": self._template_test_blocks(rows, self._template_labels_in(langs)),
        }


def _side_by_side(texts):
    return SIDE_BY_SIDE.join(dict.fromkeys(text for text in texts if text))
