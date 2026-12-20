from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import format_date, format_datetime

from odoo.addons.sol_laboratory.constants.approvals import DECISION_SIGNED, STATE_APPROVED
from odoo.addons.sol_laboratory.constants.jobs import TEST_REPORT_PREPARE_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CUSTOMER,
    MODEL_DIGITAL_SIGNING_MIXIN,
    MODEL_LOCK_MIXIN,
    MODEL_MAIL_MESSAGE,
    MODEL_PERMISSION_MIXIN,
    MODEL_QUALITY_REGISTRATION,
    MODEL_SCHEDULED_JOB,
    MODEL_SIGNATURE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import EVENT_TEST_REPORT_ISSUED
from odoo.addons.sol_laboratory.constants.portal import TEST_REPORTS_PAGE
from odoo.addons.sol_laboratory.constants.report_templates import (
    CANDIDATE_PRINT_CONTEXT,
    REPORT_NUMBER_LABEL,
    REQUEST_CODE_LABEL,
)
from odoo.addons.sol_laboratory.constants.results import KIND_DESCRIPTIVE, KIND_NOT_DETECTED
from odoo.addons.sol_laboratory.constants.signing import VERIFY_PATH
from odoo.addons.sol_laboratory.constants.tasks import REPORT_DRAFTED_TRIGGER
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT, TEST_RESULT_READER_GROUP
from odoo.addons.sol_laboratory.services.public_url import public_base_url

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_test_report as TestReportBase
else:
    TestReportBase = object

# The languages a report prints in, by the request's report language; a bilingual report puts them side by side.
PRINT_LANGS = {"vi": ("vi_VN",), "en": ("en_US",), "bilingual": ("vi_VN", "en_US")}
# The action of the lab head's signing task.
SIGNING_ACTION = "sign"
# The statuses of a report the lab head can still sign.
OPEN_STATUSES = ("draft", "signing")
# The statuses of a report that was issued; its PDF never changes.
ISSUED_STATUSES = ("issued", "delivered", "replaced")
# The statuses of the issued report its customer currently has, sent to them or not.
CURRENT_STATUSES = ("issued", "delivered")
# Samples left off the report: they have no results to report.
UNREPORTED_SAMPLE_STATUSES = ("cancelled", "rejected")


# Phiếu Kết Quả
class TestReport(models.Model, TestReportBase):
    _name = MODEL_TEST_REPORT
    # Locked while edited. Signed through its approval chain, which the digital signing mixin brings, and issued
    # as a signed PDF.
    _inherit = [MODEL_PERMISSION_MIXIN, MODEL_LOCK_MIXIN, MODEL_DIGITAL_SIGNING_MIXIN]
    _description = "Test Report"
    _order = "id desc"
    _mobile_screen = "test_report"
    # The system drafts, prepares and issues a report; nobody edits it. People sign it and record its delivery.
    _permission_actions = ("read", "sign", "deliver")
    _lock_free_buttons = ("action_download", "action_print_draft", "action_open_candidate")
    _digital_signing_report = TEST_REPORT_REPORT

    if not TYPE_CHECKING:
        # Unique number of the letter the report goes out under, from a sequence, such as 00001.2612/KQ-VTT; reserved
        # when its PDF is first prepared.
        code = fields.Char(string="Report Number", readonly=True, copy=False)
        # The test request reported.
        request_id = fields.Many2one(
            MODEL_TEST_REQUEST, string="Test Request", required=True, readonly=True, ondelete="restrict"
        )
        # The customer of the test request.
        customer_id = fields.Many2one(related="request_id.customer_id")
        # Version of the report, 1 for the first and one higher for each version a change request creates.
        version = fields.Integer(required=True, default=1, readonly=True, copy=False)
        # The version this report replaces; empty for version 1.
        replaces_id = fields.Many2one(MODEL_TEST_REPORT, readonly=True, copy=False, ondelete="restrict")
        # Where the report is in its signing and delivery: approved but waiting for its digitally signed PDF while
        # pending, and sent to the customer once its delivery is recorded.
        status = fields.Selection(
            [
                ("draft", "Draft"),
                ("signing", "Signing"),
                ("pending_signing", "Pending Digital Signing"),
                ("issued", "Issued"),
                ("delivered", "Sent to Customer"),
                ("replaced", "Replaced"),
            ],
            required=True,
            default="draft",
            readonly=True,
            copy=False,
            index=True,
        )
        # Language the report is issued in, taken from the request: Vietnamese, English or both side by side.
        language = fields.Selection(
            [("vi", "Vietnamese"), ("en", "English"), ("bilingual", "Bilingual")], required=True, readonly=True
        )
        # When the report was issued.
        issued_at = fields.Datetime(readonly=True, copy=False)
        # The PDF of the issued report.
        attachment_id = fields.Many2one("ir.attachment", string="PDF", readonly=True, copy=False, ondelete="restrict")
        # How the report reaches the customer, as the request says.
        delivery_method = fields.Selection(related="request_id.delivery_method")
        # How to deliver when the method is other, or details such as the postal address.
        delivery_note = fields.Text(related="request_id.delivery_note")
        # The contact who receives the report: the request's recipient, or else the customer.
        recipient_id = fields.Many2one("res.partner", string="Recipient", compute="_compute_recipient_id")
        # Samples of the request, whose untested material the customer may take back when collecting the report.
        sample_ids = fields.One2many(
            related="request_id.sample_ids", string="Samples", groups="sol_laboratory.group_permission_sample_read_all"
        )
        # The reported results the report prints: those of the request's tests that are not cancelled.
        result_ids = fields.Many2many(
            MODEL_TEST_RESULT,
            string="Results",
            compute="_compute_result_ids",
            compute_sudo=True,
            groups=TEST_RESULT_READER_GROUP,
        )

    _code_unique = models.Constraint("UNIQUE(code)", "The number of a test report must be unique.")
    _version_unique = models.Constraint("UNIQUE(request_id, version)", "A test request has one report per version.")
    _replaces_unique = models.Constraint("UNIQUE(replaces_id)", "A report is replaced by one newer version.")

    @api.depends("code", "request_id.code")
    @api.depends_context("lang")
    def _compute_display_name(self):
        for report in self:
            report.display_name = report.code or self.env._("Draft report of %s", report.sudo().request_id.code)

    @api.depends("request_id.report_recipient_id", "request_id.customer_id")
    def _compute_recipient_id(self):
        for report in self:
            request = report.sudo().request_id
            report.recipient_id = request.report_recipient_id or request.customer_id.partner_id

    @api.depends(
        "request_id.sample_ids.status",
        "request_id.sample_ids.test_ids.status",
        "request_id.sample_ids.test_ids.result_ids.is_reported",
        "request_id.sample_ids.test_ids.result_ids.is_replaced",
    )
    def _compute_result_ids(self):
        for report in self:
            samples = report.request_id.sample_ids.filtered(
                lambda sample: sample.status not in UNREPORTED_SAMPLE_STATUSES
            )
            tests = samples.test_ids.filtered(lambda test: test.status != "cancelled")
            report.result_ids = tests.result_ids.filtered(lambda result: result.is_reported and not result.is_replaced)

    def write(self, vals):
        if not self.env.su:
            raise UserError(self.env._("A test report changes only through its signing and delivery."))
        return super().write(vals)

    @api.model
    def _draft_for(self, requests):
        """Give each completed request its draft report, or start the signing of its rejected one again, and give the
        lab head a signing task."""
        reports = self.sudo().search([("request_id", "in", requests.ids), ("status", "in", OPEN_STATUSES)])
        # The lab head's rejection stays on record; the report is signed again from the first level.
        reports._approval_restart()
        drafted = requests.sudo() - reports.request_id
        reports |= self.sudo().create(
            [{"request_id": request.id, "language": request.report_language} for request in drafted]
        )
        for report in reports:
            report._open_signing_task()
        return reports

    @api.model
    def _follow_request_language(self, requests):
        """A draft report takes its request's new language, and its PDF is prepared again from a template of that
        language. A report already in signing keeps the language its signers read."""
        reports = (
            self.sudo()
            .search([("request_id", "in", requests.ids), ("status", "=", "draft")])
            .filtered(lambda report: report.language != report.request_id.report_language)
        )
        for report in reports:
            report.write({"language": report.request_id.report_language, "template_version_id": False})
        if reports:
            self.env[MODEL_SCHEDULED_JOB].sudo()._by_key(TEST_REPORT_PREPARE_JOB).cron_id.sudo()._trigger()

    def action_reject(self, reason, results=None):
        """The lab head rejects the report, naming the results to check again; they go back to their department."""
        self.ensure_one()
        # A call through the API names the results by their ids.
        results = self.env[MODEL_TEST_RESULT].browse(getattr(results, "ids", results) or [])
        if not results:
            raise UserError(self.env._("Name the results to check again."))
        if results - self.sudo().result_ids:
            raise UserError(self.env._("Only results printed on the report can be checked again."))
        result = super().action_reject(reason)
        results.sudo()._send_back(
            self.env._("Report of %(request)s rejected: %(reason)s", request=self.sudo().request_id.code, reason=reason)
        )
        return result

    def action_download(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": f"/web/content/{self.attachment_id.id}?download=true",
            "target": "self",
        }

    def action_print_draft(self):
        # The report does not use the company's document layout, so printing never asks to configure it.
        return self.env.ref(TEST_REPORT_REPORT).report_action(self, config=False)

    def _results_approved(self):
        """True once the results the report prints are approved: its request is completed, or it replaces an issued
        report and its corrected results are approved again, while its request stays reported."""
        report = self.sudo()
        return report.request_id.status == "completed" or bool(
            report.replaces_id and all(result.status == STATE_APPROVED for result in report.result_ids)
        )

    def _open_signing_task(self, note=None):
        """Give the lab head a signing task for the report unless it has one: a rejection keeps it until the results
        are approved again. The job that prepares the report's PDF is woken."""
        self.ensure_one()
        tasks = self.env[MODEL_TASK]
        if not tasks._system_tasks_of(self, SIGNING_ACTION):
            tasks._create_for_event(REPORT_DRAFTED_TRIGGER, document=self, **({"note": note} if note else {}))
        self.env[MODEL_SCHEDULED_JOB].sudo()._by_key(TEST_REPORT_PREPARE_JOB).cron_id.sudo()._trigger()

    def _approval_check_actor(self, rejecting=False):
        if self.status not in OPEN_STATUSES or not self._results_approved():
            raise UserError(self.env._("A report is signed once every result of its test request is approved."))
        return super()._approval_check_actor(rejecting)

    def _approval_process_completed(self):
        return self.status in ISSUED_STATUSES

    def _change_request_action(self):
        # Nobody edits a report, so the people who deliver reports raise change requests on issued ones.
        return "deliver"

    def _change_request_open(self):
        # One replacement at a time: the current report takes no new change request while its replacement is open.
        return self.status in CURRENT_STATUSES and not self.sudo().search_count(
            [("replaces_id", "=", self.id)], limit=1
        )

    def _new_version(self, change_request):
        """Create the current report's next version, a draft the lab head signs; the current report stays as it is, and
        offered in the portal, until that version is issued."""
        self.ensure_one()
        report = self.sudo()
        version = report.create(
            {
                "request_id": report.request_id.id,
                "language": report.request_id.report_language,
                "version": report.version + 1,
                "replaces_id": report.id,
            }
        )
        version._open_signing_task(change_request.requested_change)
        return version

    def _notify_issued(self):
        """Tell the customer the results are released, once for each issued report."""
        self.ensure_one()
        event, document, partner, body = self._issued_notice()
        self.env[MODEL_MAIL_MESSAGE].raise_event(
            event,
            document,
            f"test_report:{self.id}:issued",
            body,
            subject=self.code,
            partners=partner,
            reference=self.code,
        )

    def _email_facts(self):
        """The report number, its test request and when it was issued, as a customer's email sums them up."""
        self.ensure_one()
        facts = [(self.env._("Report number"), self.code), (self.env._("Test request"), self.request_id.code)]
        if self.issued_at:
            facts.append((self.env._("Issued on"), format_date(self.env, self.issued_at)))
        return facts

    def _issued_notice(self):
        """The event raised, the document the results are released on, the contact told and the text in their
        language. E-commerce releases the results of an order on the order, to its contact."""
        request = self.request_id
        partner = request.customer_id.partner_id
        env = self.with_context(lang=partner.lang).env
        if self.replaces_id:
            body = env._(
                "Report %(report)s of test request %(request)s is revised and replaces report %(replaced)s, which is "
                "no longer valid. Download the revised report from your portal.",
                request=request.code,
                report=self.code,
                replaced=self.replaces_id.code,
            )
        else:
            body = env._(
                "The results of test request %(request)s are ready. Download report %(report)s from your portal.",
                request=request.code,
                report=self.code,
            )
        return EVENT_TEST_REPORT_ISSUED, self, partner, body

    @api.model
    def _portal_domain(self, user):
        """The current reports of the portal user's customer, sent to them or not; a replaced version is no longer
        offered."""
        customer = self.env[MODEL_CUSTOMER]._of_user(user)
        return Domain("status", "in", CURRENT_STATUSES) & Domain("request_id.customer_id", "=", customer.id)

    def _portal_notice_url(self):
        """A notice about a report opens the customer's test reports, where it is downloaded."""
        return TEST_REPORTS_PAGE

    def _print_langs(self):
        return PRINT_LANGS[self.language or ""]

    def _files_locked(self):
        """True when a report's PDF can no longer change: it is issued."""
        return any(report.status in ISSUED_STATUSES for report in self)

    def _print_env(self):
        # Printing reads what the report shows with full rights; TestReportDocument checks who may print.
        return self.sudo().with_context(lang=self._print_langs()[0]).env

    def _in_langs(self, read):
        """What read(env) gives in each language of the report, side by side."""
        return _side_by_side(read(self.sudo().with_context(lang=lang).env) for lang in self._print_langs())

    def _replacement_note(self):
        """What a report that replaces an issued one prints under its number: the report it replaces, when that was
        issued and why it changed, in the report's languages; empty for a first version."""
        self.ensure_one()
        report = self.sudo()
        replaced = report.replaces_id
        if not replaced:
            return ""
        change = report.env[MODEL_CHANGE_REQUEST].search(
            [("document_model", "=", report._name), ("new_document_id", "=", report.id)], limit=1
        )
        return report._in_langs(
            lambda env: env._(
                "This report replaces report %(report)s issued on %(date)s. Reason: %(reason)s",
                report=replaced.code,
                date=format_date(env, replaced._report_day()),
                reason=change.reason or "",
            )
        )

    def _report_day(self):
        """The day the report was issued, or today for a draft, in the laboratory's time zone."""
        return self._laboratory_day(self.issued_at or fields.Datetime.now())

    def _laboratory_day(self, moment):
        return fields.Datetime.context_timestamp(self.with_context(tz=self.env.company.tz or "UTC"), moment).date()

    def _print_labels(self):
        """The report's headings in its languages."""
        return self._labels_in(self._print_langs())

    @api.model
    def _labels_in(self, langs):
        """The headings of a report, side by side in the languages."""

        verify_url = f"{public_base_url(self.env)}{VERIFY_PATH}"

        def labels(env):
            return {
                "title": env._("Test Report"),
                "draft": env._("Draft, not digitally signed"),
                "verify": env._("Digitally signed. Verify this report at %s", verify_url),
                "customer": env._("Customer"),
                "address": env._("Address"),
                "received": env._("Samples Received"),
                "date": env._("Report Date"),
                "sample": env._("Sample"),
                "lab_code": env._("Lab Code"),
                "conclusion": env._("Conclusion"),
                "basis": env._("Basis"),
                "decision_rule": env._("Decision Rule"),
                "parameter": env._("Parameter"),
                "result": env._("Result"),
                "unit": env._("Unit"),
                "limit": env._("Limit"),
                "method": env._("Method"),
                "signatures": env._("Approved By"),
                "signed": env._("Signed By"),
                "verification": env._("Verification QR"),
                "replaces": env._("Replaced Report"),
                "results": env._("Samples and Results"),
                "sample_type": env._("Sample Type"),
                "test_type": env._("Test Type"),
                "received_samples": env._("Received Samples"),
                "condition": env._("Condition"),
                "analysis_started": env._("Analysis Started"),
                "no": env._("No."),
                "phone": env._("Phone"),
                "tax_id": env._("Tax ID"),
            }

        per_lang = [labels(self.with_context(lang=lang).env) for lang in langs]
        return {
            **{key: _side_by_side(texts[key] for texts in per_lang) for key in per_lang[0]},
            "number": REPORT_NUMBER_LABEL,
            "request": REQUEST_CODE_LABEL,
        }

    @api.model
    def _letterhead(self, labels):
        """The lines a report opens with: the laboratory's name, its address, then its phone and tax number."""
        partner = self.env.company.sudo().partner_id
        address = (line.strip() for line in partner._display_address(without_name=True).splitlines())
        contact = [
            f"{labels[key]}: {value}" for key, value in (("phone", partner.phone), ("tax_id", partner.vat)) if value
        ]
        return list(filter(None, [partner.name, ", ".join(filter(None, address)), " – ".join(contact)]))

    def _letterhead_logo(self):
        """The bytes of the laboratory's logo, which a new template's letterhead prints; empty without a logo."""
        logo = self.env.company.sudo().logo
        return bytes(logo) if logo else b""

    def _print_header(self):
        """The customer, the dates and the numbers the report starts with."""
        report = self.sudo()
        env = report._print_env()
        name, address = report.request_id._report_party_lines()
        received = sorted(filter(None, report.result_ids.sample_id.mapped("received_at")))
        # The first and the last day samples arrived.
        received_days = [report._laboratory_day(moment) for moment in received[:1] + received[-1:]]
        return {
            "number": report.code or "",
            "request": report.request_id.code,
            "customer": name,
            "address": address,
            "received": " – ".join(dict.fromkeys(format_date(env, day) for day in received_days)),
            "date": format_date(env, report._report_day()),
        }

    def _print_samples(self):
        """Each sample the report covers, with its conclusion and one row per reported result."""
        results = self.sudo().result_ids.sorted("id")
        marks = self._print_marks(results.parameter_method_id)
        env = self._print_env()
        samples = []
        for sample, own in sorted(results.grouped("sample_id").items(), key=lambda item: item[0].code):
            compared = any(own.mapped("comparison_requested"))
            rows = [self._print_row(result, marks.get(result.parameter_method_id, ""), env, compared) for result in own]
            samples.append(
                {
                    "name": sample.customer_sample_name,
                    "code": sample.code,
                    "test_type": self._print_test_type(own),
                    "conclusion": self._print_conclusion(own),
                    "basis": self._print_basis(own),
                    "decision_rule": self._print_decision_rule(own),
                    "rows": rows,
                }
            )
        return samples

    def _print_marks(self, ways):
        """The marks of the registrations and designations valid on the report date, by the ways of testing they cover."""
        registrations = (
            self.env[MODEL_QUALITY_REGISTRATION]
            .sudo()
            .search(
                [
                    ("parameter_method_ids", "in", ways.ids),
                    ("report_mark", "!=", False),
                    "|",
                    ("valid_until", "=", False),
                    ("valid_until", ">=", self._report_day()),
                ]
            )
        )
        return {
            way: " ".join(
                registration.report_mark
                for registration in registrations.filtered(lambda r, way=way: way in r.parameter_method_ids)
                if registration.report_mark
            )
            for way in ways
        }

    def _print_conclusion(self, results):
        """The sample's conclusion within the requested comparison: any failure fails it, it passes only when every
        compared result passes, and otherwise its basis is insufficient. Without a requested comparison it has none."""
        compared = results.filtered("comparison_requested")
        if not compared:
            return ""
        codes = ", ".join(compared.regulation_id.mapped("code"))
        conclusions = set(compared.mapped("conclusion"))
        if "fail" in conclusions:
            return self._in_langs(lambda env: env._("Does not meet %s for the compared parameters", codes))
        if conclusions == {"pass"}:
            return self._in_langs(lambda env: env._("Meets %s for the compared parameters", codes))
        return self._in_langs(lambda env: env._("Insufficient basis to conclude against %s", codes))

    def _print_test_type(self, results):
        """The groups of the sample's reported parameters, such as Heavy metals, in the order of its results."""
        return self._in_langs(
            lambda env: ", ".join(dict.fromkeys(results.with_env(env).parameter_id.main_group_id.mapped("name")))
        )

    def _print_basis(self, results):
        """What the sample's conclusion rests on: each compared regulation, the document that issued it and the clauses
        that set its limits. Without a requested comparison it has none."""
        compared = results.filtered("comparison_requested")
        if not compared:
            return ""

        def basis(env):
            parts = []
            for regulation, own in compared.grouped("regulation_id").items():
                if not regulation:
                    continue
                text = regulation.code or ""
                if regulation.issuing_document:
                    text = env._(
                        "%(regulation)s, issued by %(document)s", regulation=text, document=regulation.issuing_document
                    )
                clauses = ", ".join(dict.fromkeys(filter(None, own.with_env(env).mapped("limit_clause"))))
                if clauses:
                    text = env._("%(regulation)s; limits set by %(clauses)s", regulation=text, clauses=clauses)
                parts.append(text)
            return ". ".join(parts)

        return self._in_langs(basis)

    def _print_decision_rule(self, results):
        """How a compared result passes or fails, printed beside the sample's conclusion."""
        if not results.filtered("comparison_requested"):
            return ""
        return self._in_langs(
            lambda env: env._(
                "Each result passes when its measured value is within the limit; measurement uncertainty is not "
                "taken into account."
            )
        )

    def _print_row(self, result, marks, env, compared):
        """The result's row. A sample with a requested comparison also prints the limit and the assessment, empty for
        its results outside it."""
        parameter = self._in_langs(lambda lang_env: result.with_env(lang_env).parameter_id.name)
        row = {
            "parameter": f"{parameter} {marks}".strip(),
            "result": self._print_result(result, env),
            "unit": result.unit_id.name or "",
        }
        if compared:
            row["limit"] = self._print_limit(result, env)
            row["conclusion"] = self._in_langs(
                lambda lang_env: dict(result._fields["conclusion"]._description_selection(lang_env)).get(
                    result.conclusion, ""
                )
            )
        row["method"] = result.parameter_method_id.method_id.code or ""
        return row

    def _print_result(self, result, env):
        """The result's printed text: a result not detected or described in each language of the report, a number in
        the first one's format."""
        if result.result_kind in (KIND_NOT_DETECTED, KIND_DESCRIPTIVE):
            return self._in_langs(lambda lang_env: result.with_env(lang_env).value_display)
        return result.with_env(env).value_display or ""

    def _print_limit(self, result, env):
        if not result.comparison_requested:
            return ""
        if result.limit_missing:
            return self._in_langs(lambda lang_env: lang_env._("No limit for this sample type"))
        if result.limit_text:
            return self._in_langs(lambda lang_env: result.with_env(lang_env).limit_text)
        limit = result._limit_range(env)
        if not limit:
            return ""
        unit = result.limit_unit_id
        return f"{limit} {unit.name}" if unit and unit != result.unit_id else limit

    def _print_for_review(self):
        """True while the report renders as the PDF prepared for the lab head's review."""
        return bool(self.env.context.get(CANDIDATE_PRINT_CONTEXT))

    def _print_draft_mark(self):
        """True when the report prints marked as a draft: under approval, unless it renders as the PDF to review."""
        self.ensure_one()
        return self._digital_signing_draft() and not self._print_for_review()

    def _print_signers(self, report_signers=True, result_approvers=True):
        """Who approved the results unless result_approvers is false, then who signed the report unless report_signers
        is false; testers who only sent a result are left out."""
        report = self.sudo()
        sending = {result.id: result._approval_sending_level() for result in report.result_ids}
        rows = self.env[MODEL_SIGNATURE].sudo()
        if result_approvers:
            rows = rows.search(
                [
                    ("document_model", "=", MODEL_TEST_RESULT),
                    ("document_id", "in", report.result_ids.ids),
                    ("decision", "=", DECISION_SIGNED),
                    ("withdrawn_at", "=", False),
                ]
            ).filtered(lambda row: row.level_id != sending[row.document_id])
        if report_signers:
            rows += report._approval_open_rows().filtered(lambda row: row.decision == DECISION_SIGNED).sorted("id")
        signers = {
            (row.signer_id.id, row.level_id.id): {
                "name": row.signer_name,
                "level": report._in_langs(lambda env, level=row.level_id: level.with_env(env).name),
                # The copy of the signer's image the signature kept; empty for a signature given before images.
                "image": row.signature_attachment_id,
                "signed_at": row.create_date,
                "signed_on": report._print_signed_at(row.create_date),
            }
            for row in rows
        }
        return list(signers.values())

    def _print_signed_at(self, moment):
        """When a signature was given, as the report prints it in the laboratory's time zone."""
        if not moment:
            return ""
        return format_datetime(self._print_env(), moment, tz=self.env.company.tz or "UTC", dt_format="short")


def file_stem(number):
    """The report number as the name of a file: its slash would make it a folder."""
    return (number or "").replace("/", "-")


def _side_by_side(texts):
    # A bilingual report shows each text in Vietnamese and English, once when both are the same.
    return " / ".join(dict.fromkeys(text for text in texts if text))
