from typing import TYPE_CHECKING, cast

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_date, format_datetime

from odoo.addons.sol_laboratory.constants.laboratory_files import FILE_READ, GENERATED, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DOCUMENT_LOCK,
    MODEL_IR_ACTIONS_REPORT,
    MODEL_LABORATORY_CONTENT,
    MODEL_LABORATORY_EDITING_SESSION,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_REPORT_TEMPLATE,
    MODEL_REPORT_TEMPLATE_VERSION,
    MODEL_TEST_REPORT,
    MODEL_TEST_REPORT_CANDIDATE,
    MODEL_TEST_REPORT_DRAFT,
    MODEL_TEST_REPORT_REVIEW,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.report_templates import (
    ARCHIVED,
    AVAILABLE,
    CANDIDATE_ISSUED,
    CANDIDATE_PRINT_CONTEXT,
    CANDIDATE_REVIEW,
    DOCUMENT_TEST_REPORT,
    ISSUE_BINDINGS,
    REPLACEMENT_BINDING,
    REPORT_GENERATION_CONTEXT,
    REQUIRED_BINDINGS,
)
from odoo.addons.sol_laboratory.constants.signing import (
    UNSIGNED_PRINT_CONTEXT,
    VERIFICATION_QR_PIXELS,
    VERIFY_PATH,
)
from odoo.addons.sol_laboratory.constants.xml_ids import (
    REPORT_DRAFTS_FOLDER,
    TEST_REPORT_REPORT,
    TEST_RESULT_READER_GROUP,
)
from odoo.addons.sol_laboratory.models.testing.test_report import ISSUED_STATUSES, PRINT_LANGS, file_stem
from odoo.addons.sol_laboratory.services import laboratory_bucket, report_docx, report_stamp
from odoo.addons.sol_laboratory.services.editing_service_health import is_editing_service_configured
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.services.report_docx import (
    CENTER,
    details,
    paragraph,
    picture,
    signature_box,
    signatures,
    table,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportBase
else:
    TestReportBase = object

# The details printed under a sample's heading, by their label keys; the sample's values use code for lab_code.
SAMPLE_DETAILS = (
    "lab_code",
    "sample_type",
    "test_type",
    "received_samples",
    "condition",
    "analysis_started",
    "conclusion",
    "basis",
    "decision_rule",
)
# The share of the page width each column of a results table takes, and the columns printed centered.
COLUMN_WEIGHTS = {"no": 8, "parameter": 23, "result": 12, "unit": 9, "limit": 13, "conclusion": 13, "method": 18}
CENTERED_COLUMNS = ("no", "result", "unit", "limit", "conclusion")
# The bindings MediLab checks against business records before preparing the PDF.
BUSINESS_BINDINGS = tuple(name for name in REQUIRED_BINDINGS if name not in ISSUE_BINDINGS)


# Phiếu Kết Quả: its DOCX draft, generated from a template version, and the PDF prepared from it for the lab head's
# review. Nobody edits the draft.
class TestReport(models.Model, TestReportBase):
    _inherit = MODEL_TEST_REPORT
    _audit_children = ("draft_ids", "candidate_ids")

    if not TYPE_CHECKING:
        # The template version the report's draft is generated from.
        template_version_id = fields.Many2one(
            MODEL_REPORT_TEMPLATE_VERSION, string="Template Version", readonly=True, copy=False, ondelete="restrict"
        )
        # The DOCX of the report; each generation and each filling of the issue details is one of its versions.
        draft_file_id = fields.Many2one(
            MODEL_LABORATORY_FILE, string="DOCX Draft", readonly=True, copy=False, ondelete="restrict"
        )
        # Every generation of the draft, the latest first.
        draft_ids = fields.One2many(MODEL_TEST_REPORT_DRAFT, "report_id", string="Generated Drafts")
        # Every PDF prepared for review, the latest first.
        candidate_ids = fields.One2many(MODEL_TEST_REPORT_CANDIDATE, "report_id", string="Prepared PDFs")
        # The prepared PDF waiting for the lab head's review and signature; the sign button names it, so a signer never
        # signs a PDF prepared after the one they reviewed.
        candidate_id = fields.Many2one(MODEL_TEST_REPORT_CANDIDATE, string="PDF to Sign", compute="_compute_candidate")
        # True while a prepared PDF waits for the lab head's review.
        has_candidate = fields.Boolean(string="PDF Waiting for Review", compute="_compute_candidate")
        # True while that PDF still matches its template version, its draft and the business records.
        candidate_current = fields.Boolean(compute="_compute_candidate")
        # True while a PDF can be prepared: the report is unsigned and its results are approved.
        pdf_preparable = fields.Boolean(compute="_compute_candidate")
        # True when the installation has ONLYOFFICE, so the PDF is converted from a template version's DOCX; without
        # it, Odoo's own report renders the PDF and template versions do not apply.
        uses_templates = fields.Boolean(compute="_compute_uses_templates")
        # The results the report shows: the versions its issued PDF prints once it is issued, so a later correction
        # does not change what an issued version shows, and the reported results before.
        printed_result_ids = fields.Many2many(
            MODEL_TEST_RESULT,
            string="Results",
            compute="_compute_printed_result_ids",
            compute_sudo=True,
            groups=TEST_RESULT_READER_GROUP,
        )

    _draft_file_unique = models.Constraint("UNIQUE(draft_file_id)", "A DOCX draft belongs to one test report.")

    @api.depends("candidate_ids.status", "status", "request_id.status", "draft_file_id.current_version_id")
    def _compute_candidate(self):
        for report in self:
            candidate = report.sudo()._candidate()
            report.candidate_id = candidate
            report.has_candidate = bool(candidate)
            report.candidate_current = bool(candidate) and candidate._is_current()
            report.pdf_preparable = bool(report.id) and report.sudo()._pdf_blocked() is None

    def _compute_uses_templates(self):
        self.uses_templates = is_editing_service_configured()

    @api.depends("status", "result_ids", "candidate_ids.status", "candidate_ids.result_ids")
    def _compute_printed_result_ids(self):
        for report in self:
            issued = report.candidate_ids.filtered(lambda candidate: candidate.status == CANDIDATE_ISSUED)[:1]
            printed = issued.result_ids if report.status in ISSUED_STATUSES else issued.result_ids.browse()
            # A report issued without a prepared PDF on record keeps no list of its own.
            report.printed_result_ids = printed or report.result_ids

    def _candidate(self):
        """The prepared PDF waiting for review and signature; none once the report is issued."""
        self.ensure_one()
        report = self.sudo()
        if report.status in ISSUED_STATUSES:
            return report.candidate_ids.browse()
        return report.candidate_ids.filtered(lambda candidate: candidate.status == CANDIDATE_REVIEW)[:1]

    def _pdf_blocked(self):
        """Why no PDF can be prepared now, or None when one can."""
        report = self.sudo()
        if report.status != "draft" or report._approval_has_standing():
            return self.env._("The report has signatures; its PDF stays as it was signed.")
        if not report._results_approved():
            return self.env._("A report's PDF is prepared once every result of its test request is approved.")
        return None

    def _pdf_needed(self):
        """True when the report waits for a PDF: it can be prepared and has none that is current."""
        report = self.sudo()
        candidate = report._candidate()
        return report._pdf_blocked() is None and not (candidate and candidate._is_current())

    def _check_docx_access(self, access):
        """Refuse the user reading the report's DOCX without permission to read the report and its request, and anyone
        writing it: MediLab generates the draft and nobody edits it."""
        self.ensure_one()
        if access != FILE_READ:
            raise LaboratoryFileError(
                PERMISSION_DENIED, self.env._("MediLab generates a report's draft; nobody edits it.")
            )
        try:
            self._check_permission("read")
            self.check_access("read")
            self.request_id.check_access("read")
        except AccessError:
            raise LaboratoryFileError(
                PERMISSION_DENIED, self.env._("You do not have permission to open this report's draft.")
            ) from None

    def _template_versions(self):
        """The available template versions the report may use: those of its language."""
        self.ensure_one()
        return (
            self.env[MODEL_REPORT_TEMPLATE_VERSION]
            .sudo()
            .search(
                [
                    ("state", "=", AVAILABLE),
                    ("document_type", "=", DOCUMENT_TEST_REPORT),
                    ("language", "=", self.sudo().language),
                ]
            )
        )

    def _default_template_version(self):
        """The latest available version of the first template of the report's language that has one."""
        self.ensure_one()
        return self.env[MODEL_REPORT_TEMPLATE]._available_version(DOCUMENT_TEST_REPORT, [self.sudo().language])

    def action_prepare_pdf(self):
        """The lab head has the PDF prepared again from the report's template version and the current business records;
        the PDF waiting for review becomes obsolete."""
        self.ensure_one()
        self._check_permission("sign")
        self._prepare_pdf(reason=self.env._("The PDF was prepared again."))

    def _change_template(self, version):
        """Prepare a new PDF from another available template version of the report's language; the PDF waiting for
        review becomes obsolete."""
        self.ensure_one()
        self._check_permission("sign")
        if not is_editing_service_configured():
            raise UserError(self.env._("Template versions apply only on an installation with ONLYOFFICE."))
        if version == self.sudo().template_version_id:
            raise UserError(self.env._("The report already uses this template version."))
        self._prepare_pdf(version, self.env._("Another template version was chosen."))

    def _prepare_pdf(self, version=None, reason=None):
        """Generate the draft again from the template version (the report's own by default) and the business records,
        and prepare its PDF for the lab head's review with the reserved report number. Without ONLYOFFICE, Odoo's own
        report renders the PDF instead. A failure changes nothing."""
        self.ensure_one()
        report = self.sudo()
        blocked = report._pdf_blocked()
        if blocked:
            raise UserError(blocked)
        if not is_editing_service_configured():
            with self.env[MODEL_DOCUMENT_LOCK]._operation(report):
                report._candidate()._invalidate(reason or self.env._("The PDF was prepared again."))
                return report._prepare_built_in_candidate()
        try:
            self.env[MODEL_LABORATORY_EDITING_SESSION]._check_editing_available()
        except LaboratoryFileError as error:
            raise UserError(
                self.env._("ONLYOFFICE is unavailable, so no new PDF can be prepared: %s", error.args[0])
            ) from None
        # A second start is refused while the first one converts the document.
        with self.env[MODEL_DOCUMENT_LOCK]._operation(report):
            report._candidate()._invalidate(reason or self.env._("The PDF was prepared again."))
            report._generate_draft(version)
            candidate = report._prepare_candidate()
            if not candidate._is_current():
                raise UserError(self.env._("The prepared PDF does not match the business records; prepare it again."))
            return candidate

    def _generate_draft(self, version=None):
        """Fill the template version with the report's business data, leaving the issue details empty, and store it as
        the draft's new version. A version other than the report's own must be available in its language."""
        self.ensure_one()
        report = self.sudo()
        current = report.template_version_id
        version = (version or current or report._default_template_version()).sudo()
        if not version:
            raise UserError(self.env._("No report template is available in the report's language yet."))
        if version.language != report.language or (
            version.state != AVAILABLE and not (version == current and version.state == ARCHIVED)
        ):
            raise UserError(self.env._("Choose an available template version in the report's language."))
        file = report._draft_file()
        values = {**report._binding_values(), **dict.fromkeys(ISSUE_BINDINGS, "")}
        docx = version.docx_version_id
        try:
            # A version made before the box of the report's own signatures gets it at the end of its body, and one made
            # before the verification QR gets it after the report number.
            labels = report._print_labels()
            template = report_docx.with_block(docx.content_id._read_bytes(), "report_signatures", labels["signed"])
            template = report_docx.with_block_after(
                template, "verification_qr", labels["verification"], "report_number"
            )
            if report.replaces_id:
                # Every template version gets the note of a replacement under the report number.
                template = report_docx.with_block_after(
                    template, REPLACEMENT_BINDING, labels["replaces"], "report_number"
                )
            filled = report_docx.fill(template, values, report._binding_images())
            content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(filled)
        except laboratory_bucket.BucketUnavailable:
            raise UserError(
                self.env._("The laboratory files storage is unavailable; generate the draft later.")
            ) from None
        report.template_version_id = version
        generated = file.with_context(**{REPORT_GENERATION_CONTEXT: True})._add_version(
            content=content, source=GENERATED, user=self.env.user
        )
        report.env[MODEL_TEST_REPORT_DRAFT].create(
            {
                "report_id": report.id,
                "template_version_id": version.id,
                "docx_version_id": generated.id,
                "result_ids": report.result_ids.ids,
                "snapshot": values,
            }
        )
        return generated

    def _latest_draft(self):
        """The report's last generated draft."""
        self.ensure_one()
        return self.env[MODEL_TEST_REPORT_DRAFT].sudo().search([("report_id", "=", self.id)], limit=1)

    def _draft_file(self):
        report = self.sudo()
        if not report.draft_file_id:
            folder = self.env.ref(REPORT_DRAFTS_FOLDER)
            path = f"{report.id}/{report.request_id.code}-v{report.version}.docx"
            report.draft_file_id = report.env[MODEL_LABORATORY_FILE]._get_or_create(folder, path)
        return report.draft_file_id

    def _prepare_candidate(self):
        """Freeze the draft's last generation as the PDF the lab head reviews and signs, with the reserved report
        number."""
        report = self.sudo()
        file = report.draft_file_id
        file._lock_for_new_version()
        current = file.current_version_id
        business = report._binding_values()
        day = report._laboratory_day(fields.Datetime.now())
        number = report._reserve_number(day)
        try:
            docx = report._with_signature_box(current.content_id._read_bytes(), business)
            report._check_draft_matches(docx, business)
            final = report_docx.fill(
                docx,
                {
                    "report_number": number,
                    "report_date": format_date(report._print_env(), day),
                    "verification_qr": [picture(report._verification_qr())],
                },
            )
            content = self.env[MODEL_LABORATORY_CONTENT]._store_bytes(final)
        except report_docx.ReportDocumentInvalid:
            raise UserError(self.env._("The draft is not a DOCX document that can be read.")) from None
        except laboratory_bucket.BucketUnavailable:
            raise UserError(self.env._("The laboratory files storage is unavailable; prepare the PDF later.")) from None
        final_version = file.with_context(**{REPORT_GENERATION_CONTEXT: True})._add_version(
            content=content, source=GENERATED, user=self.env.user, base_version=current
        )
        candidates = self.env[MODEL_TEST_REPORT_CANDIDATE]
        pdf = candidates._convert(final_version.content_id, f"{file_stem(number)}.docx")
        return candidates._store(report, final_version, pdf, business, number, day)

    def _prepare_built_in_candidate(self):
        """Render the report with Odoo's own report as the PDF the lab head reviews and signs, with the reserved report
        number."""
        report = self.sudo()
        business = report._binding_values()
        day = report._laboratory_day(fields.Datetime.now())
        report._reserve_number(day)
        pdf, _report_type = (
            self.env[MODEL_IR_ACTIONS_REPORT]
            .sudo()
            # The PDF is what the lab head signs, so it is rendered as a PDF even where tests would get its HTML.
            .with_context(**{UNSIGNED_PRINT_CONTEXT: True, CANDIDATE_PRINT_CONTEXT: True}, force_report_rendering=True)
            ._render_qweb_pdf(TEST_REPORT_REPORT, report.ids)
        )
        no_docx = self.env[MODEL_LABORATORY_FILE_VERSION]
        return self.env[MODEL_TEST_REPORT_CANDIDATE]._store(report, no_docx, pdf, business, report.code, day)

    def _reserve_number(self, day):
        """The report's number, reserved for this version of the report when its PDF is first prepared on the day; issuing
        the report makes it official. A reservation abandoned with its preparation is never given to another report."""
        report = self.sudo()
        if not report.code:
            # The module ships the report sequence, so a number always comes back; its count restarts each year.
            report.code = cast("str", self.env["ir.sequence"].next_by_code(MODEL_TEST_REPORT, sequence_date=day))
        return report.code

    def _with_signature_box(self, docx, values):
        """Give a draft generated before the box of the report's own signatures that block and its marker."""
        if "report_signatures" in report_docx.bindings(docx):
            return docx
        with_box = report_docx.with_block(docx, "report_signatures", self._print_labels()["signed"])
        return report_docx.fill(with_box, {"report_signatures": values["report_signatures"]})

    def _check_draft_matches(self, docx, values):
        """Refuse a draft whose template misses bindings or whose business bindings do not print the business
        records."""
        try:
            saved = report_docx.bindings(docx)
            expected = report_docx.bindings(report_docx.fill(docx, values, self._binding_images()))
        except report_docx.ReportDocumentInvalid:
            raise UserError(self.env._("The draft is not a DOCX document that can be read.")) from None
        missing = [name for name in REQUIRED_BINDINGS if name not in saved]
        changed = [name for name in BUSINESS_BINDINGS if name in saved and saved[name] != expected[name]]
        if missing:
            raise UserError(self.env._("The draft misses bindings, generate it again: %s", ", ".join(missing)))
        if changed:
            raise UserError(
                self.env._(
                    "The draft no longer prints the business records for %s; correct the records through their "
                    "workflow and prepare the PDF again.",
                    ", ".join(changed),
                )
            )

    def action_open_candidate(self):
        """Show the PDF waiting for review, from where the lab head signs or rejects it."""
        self.ensure_one()
        if not self._candidate():
            raise UserError(self.env._("The report has no PDF waiting for review."))
        review = self.env[MODEL_TEST_REPORT_REVIEW].create({"report_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Review the Report"),
            "res_model": MODEL_TEST_REPORT_REVIEW,
            "res_id": review.id,
            "view_mode": "form",
            "target": "new",
        }

    def action_reject(self, reason, results=None):
        result = super().action_reject(reason, results)
        self._candidate()._invalidate(self.env._("The lab head rejected the report."))
        return result

    def _binding_values(self):
        """The business values the report's bindings print, by binding name, in the report's language whoever asks."""
        self.ensure_one()
        report = self.sudo().with_context(lang=self.sudo()._print_langs()[0])
        header = report._print_header()
        labels = report._print_labels()
        return {
            "request_code": header["request"],
            "customer_name": header["customer"] or "",
            "customer_address": header["address"],
            "received_dates": header["received"],
            "samples": report._sample_blocks(report._binding_samples(), labels),
            # The report's own signatures come after its PDF is prepared, so they are stamped in its box later.
            "approvers": report._approver_blocks(report._print_signers(report_signers=False)),
            "report_signatures": [signature_box(report._signature_box_marker())],
            # Only a replacement prints it, so the first versions keep the business values their PDFs were made from.
            **({REPLACEMENT_BINDING: [paragraph(report._replacement_note())]} if report.replaces_id else {}),
        }

    def _signature_box_marker(self):
        """The marker the box of the report's own signatures prints."""
        self.ensure_one()
        return report_stamp.marker(self.id)

    def _binding_images(self):
        """The signature images the approvers binding prints, by the key its block names them with."""
        self.ensure_one()
        return {
            signer["image"].checksum: bytes(signer["image"].raw)
            for signer in self.sudo()._print_signers(report_signers=False)
            if signer["image"]
        }

    def _binding_samples(self):
        """Each sample the report covers, with its details, conclusion and one row per reported result."""
        report = self.sudo()
        env = report._print_env()
        results = report.result_ids.sorted("id")
        marks = report._print_marks(results.parameter_method_id)
        samples = []
        for sample, own in sorted(results.grouped("sample_id").items(), key=lambda item: item[0].code):
            # A result without a recorded start, such as one measured without a booking, started when it was entered.
            starts = [start for result in own if (start := result.started_at or result.entered_at)]
            compared = any(own.mapped("comparison_requested"))
            samples.append(
                {
                    "name": sample.customer_sample_name or "",
                    "code": sample.code or "",
                    "sample_type": report._in_langs(
                        lambda lang_env, sample=sample: sample.with_env(lang_env).sample_type_id.name
                    ),
                    "test_type": report._print_test_type(own),
                    "received_samples": report._in_langs(
                        lambda lang_env, sample=sample: sample.with_env(lang_env)._received_text()
                    ),
                    "condition": report._in_langs(
                        lambda lang_env, sample=sample: dict(
                            sample._fields["condition"]._description_selection(lang_env)
                        ).get(sample.condition or "", "")
                    )
                    if sample.condition
                    else "",
                    "analysis_started": format_date(env, report._laboratory_day(min(starts))) if starts else "",
                    "conclusion": report._print_conclusion(own),
                    "basis": report._print_basis(own),
                    "decision_rule": report._print_decision_rule(own),
                    "rows": [
                        report._print_row(result, marks.get(result.parameter_method_id, ""), env, compared)
                        for result in own
                    ],
                }
            )
        return samples

    @api.model
    def _sample_blocks(self, samples, labels):
        """The paragraphs and tables of the samples binding: each sample's heading, details, conclusion and results."""
        blocks = []
        for sample in samples:
            values = {**sample, "lab_code": sample["code"]}
            blocks.append(paragraph(f"{labels['sample']}: {sample['name']}", bold=True))
            blocks.append(details([labels[key], values[key]] for key in SAMPLE_DETAILS if values.get(key)))
            # Two tables in a row would join into one.
            blocks.append(paragraph(""))
            columns = ["no", *sample["rows"][0]]
            blocks.append(
                table(
                    [labels[column] for column in columns],
                    [
                        [str(number), *(row[column] for column in columns[1:])]
                        for number, row in enumerate(sample["rows"], start=1)
                    ],
                    widths=[COLUMN_WEIGHTS[column] for column in columns],
                    aligns=[CENTER if column in CENTERED_COLUMNS else None for column in columns],
                )
            )
            blocks.append(paragraph(""))
        return blocks

    @api.model
    def _approver_blocks(self, signers):
        """The blocks of the approvers binding: the approvers side by side, each level over the image of the approver's
        signature, or the room to sign without one, and the approver's name and signing time."""
        return (
            [
                signatures(
                    (
                        signer["level"],
                        signer["name"],
                        signer["image"].checksum if signer.get("image") else None,
                        signer.get("signed_on"),
                    )
                    for signer in signers
                )
            ]
            if signers
            else []
        )

    @api.model
    def _example_binding_values(self, language):
        """Example values a template version's preview prints, in the template's languages."""
        langs = PRINT_LANGS[language]
        labels = self._labels_in(langs)
        example = self.with_context(lang=langs[0]).env
        today = fields.Date.context_today(self)
        passed = dict(self.env[MODEL_TEST_RESULT]._fields["conclusion"]._description_selection(example))["pass"]
        sample = {
            "name": example._("Bottled drinking water 500 mL, lot 1001"),
            "code": "PTN.26.01.0001",
            "sample_type": example._("Bottled drinking water"),
            "test_type": f"{example._('Heavy metals')}, {example._('Physicochemical')}",
            "received_samples": f"2 × {example._('Bottle')}",
            "condition": example._("Good"),
            "analysis_started": format_date(example, today),
            "conclusion": example._("Meets %s for the compared parameters", "QCVN 6-1:2010/BYT"),
            "basis": example._(
                "%(regulation)s, issued by %(document)s",
                regulation="QCVN 6-1:2010/BYT",
                document="Circular 34/2010/TT-BYT",
            ),
            "decision_rule": example._(
                "Each result passes when its measured value is within the limit; measurement uncertainty is not "
                "taken into account."
            ),
            "rows": [
                {
                    "parameter": "Lead (Pb)",
                    "result": "0,004",
                    "unit": "mg/L",
                    "limit": "≤ 0,01",
                    "conclusion": passed,
                    "method": "SMEWW 3113B",
                },
                {
                    "parameter": "pH",
                    "result": "7,2",
                    "unit": "",
                    "limit": "6,5 – 8,5",
                    "conclusion": passed,
                    "method": "TCVN 6492:2011",
                },
            ],
        }
        return {
            "report_number": "00001.2601/KQ-VTT",
            "report_date": format_date(example, today),
            "request_code": "YC.26.01.0001",
            "customer_name": example._("Example Customer Co., Ltd."),
            "customer_address": example._("12 Nguyen Hue, District 1, Ho Chi Minh City"),
            "received_dates": format_date(example, today),
            "samples": self._sample_blocks([sample], labels),
            "approvers": self._approver_blocks(
                [
                    {
                        "name": example._("Example approver"),
                        "level": example._("Head of Department"),
                        "signed_on": format_datetime(example, fields.Datetime.now(), dt_format="short"),
                    }
                ]
            ),
            "report_signatures": [signature_box(report_stamp.marker(0))],
            "verification_qr": [
                picture(
                    self.env[MODEL_IR_ACTIONS_REPORT].barcode(
                        "QR",
                        f"{self.get_base_url()}{VERIFY_PATH}/example",
                        width=VERIFICATION_QR_PIXELS,
                        height=VERIFICATION_QR_PIXELS,
                    )
                )
            ],
        }
