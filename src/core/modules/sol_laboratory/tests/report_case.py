import hashlib
from ast import literal_eval
from contextlib import contextmanager
from unittest.mock import patch

from odoo.tests import new_test_user

from .editing_service import use_editing_service
from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.jobs import TEST_REPORT_PREPARE_JOB
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_ACTIONS_ACT_WINDOW,
    MODEL_REPORT_TEMPLATE,
    MODEL_ROLE,
    MODEL_SCHEDULED_JOB,
    MODEL_SIGNATURE,
    MODEL_TASK,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.report_templates import AVAILABLE
from odoo.addons.sol_laboratory.services import laboratory_bucket
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.report_stamp import marker
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.report_pdfs import docx_marker, report_pdf

# Where the in-memory bucket's objects are addressed.
BUCKET_ADDRESS = "https://bucket.lab.example/"

# Where the conversion is asked for.
CONVERSION = "odoo.addons.sol_laboratory.models.testing.test_report_candidate.convert_to_pdf"
# The PDF ONLYOFFICE answers with in the tests of the other documents' templates.
PDF = b"%PDF-1.7\n% converted document\n"
ISSUED_EVENT = "sol_laboratory.event_test_report_issued"
TEMPLATE_PERMISSIONS = (
    "report_template.read.all",
    "report_template.create.all",
    "report_template.edit.all",
    "report_template_version.read.all",
    "report_template_version.create.all",
    "report_template_version.edit.all",
    "report_template_version.archive.all",
)


class MemoryBucket:
    """The laboratory files bucket as the tests see it: objects kept in memory, addresses that are never fetched."""

    def __init__(self, case):
        self.objects = {}
        for name in ("write", "read", "read_address"):
            case.enterContext(patch.object(laboratory_bucket, name, getattr(self, f"_{name}")))

    def _write(self, key, chunks):
        data = b"".join(chunks)
        self.objects[key] = data
        return len(data), hashlib.sha256(data).hexdigest()

    @contextmanager
    def _read(self, key):
        if key not in self.objects:
            raise laboratory_bucket.BucketUnavailable(key)
        yield iter([self.objects[key]])

    def _read_address(self, key, seconds, filename):
        return f"{BUCKET_ADDRESS}{key}"


class ReportCase(ResultCase):
    """The lab head signs the report of the lead request once its results are approved and its PDF is prepared, from a
    template an administrator of templates made available; a sample delivery staff member delivers it. The bucket is in
    memory and ONLYOFFICE is up and converting."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chain = cls.approval_chain(MODEL_TEST_REPORT, (("Lab head", "qa_lab_head", False, True),))
        cls.lab_head = cls.create_person(
            "Vo Thi Giang",
            login="giang.vo",
            permissions=(
                "test_report.read.all",
                "test_report.sign.all",
                "test_report_candidate.read.all",
                "report_template_version.read.all",
                "test_request.read.all",
                "test_result.read.all",
            ),
            roles=chain.level_ids.role_id,
        )
        # Sample delivery staff claim the posting tasks of postal deliveries.
        cls.posting_role = cls.env[MODEL_ROLE].create({"name": "Sample delivery staff", "code": "qa_report_posting"})
        cls.env.ref("sol_laboratory.task_type_report_posting").role_id = cls.posting_role
        cls.courier = cls.create_person(
            "Dang Van Hai",
            login="hai.dang",
            roles=cls.posting_role,
            permissions=(
                "test_report.read.all",
                "test_report.deliver.all",
                "test_request.read.all",
                "report_template_version.read.all",
                "test_report_candidate.read.all",
            ),
        )
        cls.template_admin = cls.create_person("Ly Thi Mai", login="mai.ly", permissions=TEMPLATE_PERMISSIONS)

    def setUp(self):
        super().setUp()
        self.bucket = MemoryBucket(self)
        self.health_check = use_editing_service(self)
        self.conversion = self.enterContext(patch(CONVERSION, side_effect=self.convert))
        # The available template made for each report language.
        self.templates = {}

    def convert(self, url, sha256, title):
        """The PDF ONLYOFFICE renders from the DOCX at the address, with the signature box the DOCX keeps."""
        return report_pdf(docx_marker(self.bucket.objects[url.removeprefix(BUCKET_ADDRESS)]))

    @staticmethod
    def prepared_pdf(report):
        """The PDF prepared for review of the report."""
        return report_pdf(marker(report.id))

    @classmethod
    def portal_user(cls):
        """The portal user of a contact of the customer, who downloads its issued reports."""
        contact = cls.env["res.partner"].create({"name": "Nguyen Thi Hoa", "parent_id": cls.customer.partner_id.id})
        return new_test_user(cls.env, "hoa.portal", groups="base.group_portal", partner_id=contact.id)

    def new_template(self, language="bilingual", name="Water report"):
        return self.as_person(self.env[MODEL_REPORT_TEMPLATE], self.template_admin).create(
            {"name": name, "language": language}
        )

    def available_template(self, language="bilingual", name="Water report"):
        template = self.new_template(language, name)
        version = self.as_person(template.version_ids, self.template_admin)
        version.action_preview()
        version.action_make_available()
        self.templates.setdefault(language, template)
        return template

    def complete(self, test=None, **values):
        """Enter, send and approve the reported result of the test."""
        result = self.enter(test=test, **values)
        self.send(result)
        self.approve(result)
        return result

    def report(self):
        return self.env[MODEL_TEST_REPORT].search([("request_id", "=", self.request.id)])

    def prepare(self, report=None):
        """Prepare the report's PDF for review, as the job does, from an available template of its language, and return
        it."""
        report = (report or self.report()).sudo()
        if not report.template_version_id:
            template = self.templates.get(report.language or "") or self.available_template(report.language or "")
            report.template_version_id = template.version_ids.filtered(lambda version: version.state == AVAILABLE)
        report._prepare_pdf()
        return report._candidate()

    def signing_tasks(self, report, status="assigned"):
        return self.report_tasks(report, "sign", status)

    def report_tasks(self, report, action, status="open"):
        return self.env[MODEL_TASK].search(
            [
                ("document_model", "=", report._name),
                ("document_id", "=", report.id),
                ("action", "=", action),
                ("status", "=", status),
            ]
        )

    def start_delivery(self, report=None, person=None, method=None, claimer=None, **values):
        """Start the delivery of the issued report the way its request says, as a person who may start it: without
        Sales, whoever delivers reports. The claimer, by default that person, claims the posting task of a postal
        delivery and then records it."""
        report = report or self.report()
        request = report.sudo().request_id
        method = method or request.delivery_method
        values.setdefault("recipient", request.report_recipient_id or request.customer_id.partner_id)
        if method == "post":
            values.setdefault("note", request.delivery_note or "12 Nguyen Hue, Ho Chi Minh City")
        person = person or self.courier
        self.as_person(report, person)._start_delivery(method, values.pop("recipient"), **values)
        if method == "post":
            self.as_person(self.report_tasks(report, "post"), claimer or person).action_claim()

    def deliver_report(self, report=None, person=None):
        """Start the delivery of the issued report unless it is started, then record it unless starting sent it."""
        report = report or self.report()
        person = person or self.courier
        started = report.sudo().status == "issued" and not report.sudo().delivery_started_at
        if started:
            self.start_delivery(report, person)
        if not (started and report.sudo().delivery_method == "email"):
            self.as_person(report, person).action_record_delivery("Mai Thi Lan")

    def standing_signatures(self, report):
        """The signatures of the report that are not withdrawn."""
        return self.env[MODEL_SIGNATURE].search(
            [("document_model", "=", report._name), ("document_id", "=", report.id), ("withdrawn_at", "=", False)]
        )

    def issued_messages(self, report):
        return self.env["mail.message"].search(
            [
                ("model", "=", report._name),
                ("res_id", "=", report.id),
                ("subtype_id", "=", self.env.ref(ISSUED_EVENT).id),
            ]
        )

    def run_preparation(self):
        """Run the job that prepares the PDF of each report waiting for one."""
        self.env[MODEL_SCHEDULED_JOB]._run_key(TEST_REPORT_PREPARE_JOB)

    def sign(self, document=None):
        """Sign the document as the lab head; a report first gets its PDF prepared when none waits for review."""
        document = document or self.report()
        if document._name == MODEL_TEST_REPORT and not document.sudo()._candidate():
            self.prepare(document)
        self.as_person(document, self.lab_head).action_sign()

    def waiting_for(self, action):
        """The reports an action of the Laboratory menu lists."""
        domain = reference_as(
            self.env[MODEL_IR_ACTIONS_ACT_WINDOW], f"sol_laboratory.action_medilab_test_report_{action}"
        ).domain
        return self.env[MODEL_TEST_REPORT].search(literal_eval(assert_instance(domain, str)))
