import io
import zipfile

from lxml import etree
from PIL import Image

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools.binary import BinaryBytes

from .report_preparation_case import ReportPreparationCase
from odoo.addons.sol_laboratory.constants.laboratory_editing import OPEN
from odoo.addons.sol_laboratory.constants.laboratory_files import GENERATED, LOCKED, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_LABORATORY_EDITING_SESSION,
    MODEL_REPORT_TEMPLATE,
    MODEL_REPORT_TEMPLATE_VERSION,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.report_templates import ARCHIVED, AVAILABLE, DRAFT, REQUIRED_BINDINGS
from odoo.addons.sol_laboratory.services import report_docx
from odoo.addons.sol_laboratory.services.laboratory_file_error import LaboratoryFileError
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestReportTemplates(ReportPreparationCase):
    def draft(self, template):
        return self.as_person(template._draft_version(), self.template_admin)

    def test_new_template_starts_with_a_draft_holding_every_binding(self):
        template = self.new_template("vi", "Phiếu kết quả")
        version = template.version_ids
        self.assertEqual(version.mapped("state"), [DRAFT])
        docx = template.file_id.current_version_id
        self.assertEqual(docx.source, GENERATED)
        self.assertEqual(set(report_docx.bindings(self.docx_of(docx))), set(REQUIRED_BINDINGS))

    def test_new_template_opens_with_the_letterhead_and_the_title_over_the_number_and_the_request_code(self):
        self.env.company.partner_id.write({"phone": "028 1234 5678", "vat": "0312345678"})
        template = self.new_template("vi", "Phiếu kết quả")
        text = report_docx._text(
            report_docx._parts(self.docx_of(template.file_id.current_version_id))["word/document.xml"]
        )

        letterhead, title = text.split("Phiếu Kết Quả", 1)
        self.assertIn(self.env.company.name, letterhead)
        self.assertIn("Điện thoại: 028 1234 5678 – Mã số thuế: 0312345678", letterhead)
        self.assertTrue(title.strip().startswith("Số/No: [Số/No] Mã số/Code: [Mã số/Code]"))

    def test_samples_print_their_details_over_a_numbered_ruled_table_and_approvers_side_by_side(self):
        reports = self.env[MODEL_TEST_REPORT]
        values = reports._example_binding_values("vi")
        sample = [kind for kind, *_rest in values["samples"]]
        self.assertEqual(sample, ["paragraph", "details", "paragraph", "table", "paragraph"])
        header, rows = values["samples"][3][1:3]
        self.assertEqual(header[0], "STT")
        self.assertEqual([row[0] for row in rows], ["1", "2"])
        self.assertEqual([kind for kind, *_rest in values["approvers"]], ["signatures"])

        template = self.new_template("vi", "Phiếu kết quả")
        filled = report_docx.fill(self.docx_of(template.file_id.current_version_id), values)
        body = report_docx._parts(filled)["word/document.xml"]
        borders = [
            len(grid.findall("w:tblPr/w:tblBorders", report_docx.NS)) for grid in body.iter(report_docx._w("tbl"))
        ]
        # The letterhead, the head beside its QR code, the header details, the sample's details and the approvers have no
        # rules; the results and the box of the report's own signatures have.
        self.assertEqual(borders, [0, 0, 0, 0, 1, 0, 1])

    def test_new_template_letterhead_prints_the_laboratorys_logo(self):
        logo = io.BytesIO()
        Image.new("RGB", (40, 20), "blue").save(logo, "PNG")
        self.env.company.logo = BinaryBytes(logo.getvalue())
        docx = self.docx_of(self.new_template("vi", "Phiếu kết quả").file_id.current_version_id)

        body = report_docx._parts(docx)["word/document.xml"]
        letterhead = next(body.iter(report_docx._w("tbl")))
        names = [picture.get("name") for picture in letterhead.iter(f"{{{report_docx.WP}}}docPr")]
        self.assertEqual(names, ["Logo"])
        with zipfile.ZipFile(io.BytesIO(docx)) as archive:
            self.assertIn(logo.getvalue(), [archive.read(name) for name in archive.namelist() if "/media/" in name])

    def test_lines_that_print_nothing_are_left_out_when_asked(self):
        docx = report_docx.starter(
            "Title",
            ["Laboratory"],
            ("number", "No."),
            [("customer", "Customer"), ("contact", "Contact")],
            [("block", "payment", "Payment details"), ("line", "owed", "Owed"), ("line", "total", "Total")],
        )
        values = {"number": "1", "customer": "Example Co.", "contact": "", "payment": [], "owed": "", "total": "9"}

        kept = report_docx._text(report_docx._parts(report_docx.fill(docx, values))["word/document.xml"])
        filled = report_docx.fill(docx, values, leave_out_empty=True)
        text = report_docx._text(report_docx._parts(filled)["word/document.xml"])

        for label in ("Contact", "Payment details", "Owed"):
            self.assertIn(label, kept)
            self.assertNotIn(label, text)
        for printed in ("Customer", "Example Co.", "Total: 9"):
            self.assertIn(printed, text)

    def test_text_that_is_no_heading_or_label_is_kept_when_its_binding_prints_nothing(self):
        docx = report_docx.starter(
            "Title",
            ["Laboratory"],
            ("number", "No."),
            [],
            [("block", "payment", "Payment details"), ("line", "owed", "Owed")],
        )
        parts = report_docx._parts(docx)
        body = parts["word/document.xml"]
        w = report_docx._w
        # The paragraph before the payment details turns bold off, so it is no heading.
        heading = next(line for line in body.iter(w("p")) if report_docx._text(line) == "Payment details")
        assert_instance(heading.find("w:r/w:rPr/w:b", report_docx.NS), etree._Element).set(w("val"), "false")
        # The owed line holds the text of a content control that is no binding.
        owed = next(line for line in body.iter(w("p")) if report_docx._text(line).startswith("Owed"))
        terms = report_docx._control("terms", report_docx._run("Terms apply."))
        assert_instance(terms.find("w:sdtPr/w:tag", report_docx.NS), etree._Element).set(w("val"), "terms")
        owed.append(terms)
        docx = report_docx._write(docx, parts)

        filled = report_docx.fill(docx, {"number": "1", "payment": [], "owed": ""}, leave_out_empty=True)
        text = report_docx._text(report_docx._parts(filled)["word/document.xml"])

        self.assertIn("Payment details", text)
        self.assertIn("Terms apply.", text)

    def test_missing_binding_prevents_availability(self):
        template = self.new_template()
        version = self.draft(template)
        data = self.docx_of(template.file_id.current_version_id)
        without_samples = self.rewrite(data, b"medilab:samples", b"medilab:sample_list")
        self.save_docx(template.file_id, without_samples, self.template_admin.user_id)
        with self.assertRaisesRegex(UserError, "samples"):
            version.action_preview()
        self.assertEqual(version.state, DRAFT)
        with self.assertRaisesRegex(UserError, "samples"):
            version.action_make_available()
        self.assertEqual(version.state, DRAFT)

    def test_a_version_without_the_verification_qr_cannot_become_available(self):
        template = self.new_template()
        version = self.draft(template)
        data = self.docx_of(template.file_id.current_version_id)
        without_qr = self.rewrite(data, b"medilab:verification_qr", b"medilab:verification_code")
        self.save_docx(template.file_id, without_qr, self.template_admin.user_id)
        with self.assertRaisesRegex(UserError, "verification_qr"):
            version.action_make_available()
        self.assertEqual(version.state, DRAFT)

    def test_a_draft_from_a_version_without_the_verification_qr_gets_it_after_the_number(self):
        docx = report_docx.starter("Report", [], ("report_number", "No"), [], [("block", "samples", "Samples")])
        with_qr = report_docx.with_block_after(docx, "verification_qr", "QR", "report_number")
        body = report_docx._parts(with_qr)[report_docx.BODY].find("w:body", report_docx.NS)
        names = [name for name, _control in report_docx._controls(body)]
        self.assertEqual(names[:2], ["report_number", "verification_qr"])
        self.assertIn("verification_qr", report_docx.block_bindings(with_qr))

    def test_availability_needs_a_preview_of_the_last_save(self):
        template = self.new_template()
        version = self.draft(template)
        with self.assertRaisesRegex(UserError, "Preview"):
            version.action_make_available()
        version.action_preview()
        self.assertTrue(version.preview_attachment_id)
        laid_out = report_docx.fill(self.docx_of(version._docx()), {"customer_name": "[Khách hàng]"})
        self.save_docx(template.file_id, laid_out, self.template_admin.user_id)
        with self.assertRaisesRegex(UserError, "Preview"):
            version.action_make_available()

    def test_available_version_is_frozen_and_editing_creates_a_new_draft(self):
        version = self.template.version_ids
        self.assertEqual(version.state, AVAILABLE)
        frozen = version.docx_version_id
        self.assertEqual(frozen, self.template.file_id.current_version_id)
        with self.assertRaises(UserError):
            self.as_person(version, self.template_admin).action_edit()
        with self.assertRaises(LaboratoryFileError) as refused:
            self.save_docx(self.template.file_id, b"PK changed", self.template_admin.user_id)
        self.assertEqual(refused.exception.code, LOCKED)

        self.as_person(version, self.template_admin).action_new_draft()
        draft = self.template._draft_version()
        self.assertEqual(draft.number, 2)
        with self.assertRaisesRegex(UserError, "draft version"):
            self.as_person(version, self.template_admin).action_new_draft()
        laid_out = report_docx.fill(self.docx_of(frozen), {"customer_name": "[Khách hàng]"})
        self.save_docx(self.template.file_id, laid_out, self.template_admin.user_id)
        self.assertEqual(version.docx_version_id, frozen)
        self.assertNotEqual(draft._docx(), frozen)

    def test_reports_keep_their_version_when_it_is_archived(self):
        report = self.report()
        report._prepare_pdf()
        version = self.template.version_ids
        self.assertEqual(report.template_version_id, version)
        self.as_person(version, self.template_admin).action_archive()
        self.assertEqual(version.state, ARCHIVED)
        self.assertFalse(version.active)
        self.assertEqual(report.template_version_id, version)
        self.assertEqual(report.draft_ids.template_version_id, version)
        # It is no longer offered, and the report can still be prepared again from it.
        self.assertFalse(report._template_versions())
        report._prepare_pdf()
        self.assertEqual(report._latest_draft().template_version_id, version)
        with self.assertRaises(UserError):
            self.as_person(version, self.template_admin).action_unarchive()

    def test_archived_version_cannot_be_chosen_for_a_new_draft(self):
        version = self.template.version_ids
        self.as_person(version, self.template_admin).action_archive()
        with self.assertRaisesRegex(UserError, "No report template"):
            self.report()._prepare_pdf()

    def test_person_without_template_permission_changes_nothing(self):
        template = self.new_template()
        version = template.version_ids
        for action in ("action_preview", "action_make_available", "action_edit"):
            with self.subTest(action=action), self.assertRaises(AccessError):
                getattr(self.as_person(version, self.courier), action)()
        with self.assertRaises(AccessError):
            self.as_person(self.env[MODEL_REPORT_TEMPLATE], self.courier).create({"name": "Mine", "language": "vi"})
        with self.assertRaises(UserError):
            self.as_person(version, self.template_admin).write({"state": AVAILABLE})
        with self.assertRaises(UserError):
            self.as_person(self.env[MODEL_REPORT_TEMPLATE_VERSION], self.template_admin).create(
                {"template_id": template.id, "number": 9}
            )
        with self.assertRaises(LaboratoryFileError) as refused:
            template.file_id.with_user(self.courier.user_id)._check_file_access("write")
        self.assertEqual(refused.exception.code, PERMISSION_DENIED)
        self.assertEqual(version.state, DRAFT)

    def test_open_editing_session_blocks_availability(self):
        template = self.new_template()
        version = self.draft(template)
        version.action_preview()
        sessions = self.env[MODEL_LABORATORY_EDITING_SESSION].with_user(self.template_admin.user_id)
        session = sessions._open_for(template.file_id.with_user(self.template_admin.user_id))
        self.assertEqual(session.status, OPEN)
        with self.assertRaisesRegex(UserError, "still editing"):
            version.action_make_available()

    def test_open_editing_session_blocks_preview_until_it_saves(self):
        template = self.new_template()
        version = self.draft(template)
        sessions = self.env[MODEL_LABORATORY_EDITING_SESSION].with_user(self.template_admin.user_id)
        session = sessions._open_for(template.file_id.with_user(self.template_admin.user_id))
        with self.assertRaisesRegex(UserError, "not been saved"):
            version.action_preview()
        self.assertFalse(version.preview_attachment_id)

        session.sudo().last_saved_at = fields.Datetime.now()
        version.action_preview()
        self.assertTrue(version.preview_attachment_id)
