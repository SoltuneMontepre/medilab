import io
from datetime import UTC, timedelta

from odoo import fields
from odoo.tests import tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.laboratory_files import INVALID_REQUEST, NOT_FOUND, PERMISSION_DENIED
from odoo.addons.sol_laboratory.constants.medilab_mobile import ACTION_REFUSED
from odoo.addons.sol_laboratory.constants.models import MODEL_ROLE, MODEL_TEST_REPORT

ADDRESS = "12 Nguyen Hue, Ho Chi Minh City"
RECEIVER = "Mai Thi Lan"


@tagged("post_install", "-at_install")
class TestMedilabMobileReportDelivery(ReportCase, PhoneCalls):
    """The delivery of the lead request's report on Medilab Mobile: Dang Van Hai, who delivers reports, starts it
    without Sales, claims its posting task and records it; Bui Van Tam also delivers reports; the lab head reads the
    report but does not deliver it; Ho Van Phuc reads reports but not test requests, and the tester reads neither."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Sales, who start deliveries with E-commerce, hold the role the task to start one goes to.
        cls.env.ref("sol_laboratory.task_type_report_delivery").role_id = cls.env[MODEL_ROLE].create(
            {"name": "Sales", "code": "qa_sales"}
        )
        cls.contact = cls.env["res.partner"].create(
            {"name": "Bui Thi Mai", "parent_id": cls.customer.partner_id.id, "email": "mai@anphu.example"}
        )
        cls.no_email = cls.env["res.partner"].create({"name": "Tran Van Long", "parent_id": cls.customer.partner_id.id})
        cls.stranger = cls.env["res.partner"].create({"name": "Le Thi Thu", "email": "thu@other.example"})
        cls.second_courier = cls.create_person(
            "Bui Van Tam",
            login="tam.bui",
            permissions=("test_report.read.all", "test_report.deliver.all"),
            roles=cls.posting_role,
        )
        cls.report_reader = cls.create_person(
            "Ho Van Phuc",
            login="phuc.ho",
            permissions=(
                "test_report.read.all",
                "test_result.read.all",
                "report_template_version.read.all",
                "test_report_candidate.read.all",
            ),
        )
        for person in (cls.lab_head, cls.courier, cls.second_courier, cls.tester, cls.report_reader):
            person.user_id.password = PASSWORD

    def setUp(self):
        super().setUp()

        def pre_render(printing, report_ref, res_ids=None, data=None):
            res_id = res_ids if isinstance(res_ids, int) else (res_ids or [False])[0]
            html, _type = printing._render_qweb_html(report_ref, docids=res_ids, data=data)
            return {res_id: {"stream": io.BytesIO(b"%PDF-1.7\n" + html), "attachment": None}}, "pdf"

        self.patch(type(self.env["ir.actions.report"]), "_pre_render_qweb_pdf", pre_render)

    def issue(self):
        self.complete()
        self.sign()
        return self.report()

    def delivery(self, person, report, action="", body=None, method=None):
        path = f"/test-reports/{report.id}/delivery{action}"
        return self.on_phone(person, method or ("POST" if body is not None else "GET"), path, body)

    def start(self, person, report, body):
        return self.delivery(person, report, "/start", body)

    def task_screen(self, task, person):
        return self.answered(self.on_phone(person, "GET", f"/tasks/{task.id}"))["document"]

    def test_an_issued_report_gives_its_delivery_and_a_draft_none(self):
        self.complete()
        draft = self.report()
        self.prepare(draft)
        self.assertIsNone(self.answered(self.on_phone(self.lab_head, "GET", f"/test-reports/{draft.id}"))["delivery"])

        self.sign(draft)
        report = draft

        detail = self.answered(self.on_phone(self.lab_head, "GET", f"/test-reports/{report.id}"))
        delivery = self.answered(self.delivery(self.courier, report))
        self.assertEqual(detail["delivery"]["stage"], "waiting")
        self.assertEqual(
            detail["delivery"]["actions"], {"start_delivery": False, "record_delivery": False, "revoke_delivery": False}
        )
        self.assertEqual((delivery["code"], delivery["request"]), (report.code, self.request.code))
        self.assertEqual((delivery["stage"], delivery["stage_label"]), ("waiting", "Not Started"))
        self.assertEqual(delivery["customer"], self.customer.name)
        self.assertEqual(delivery["recipient"]["id"], self.customer.partner_id.id)
        self.assertEqual(delivery["start_refusal"], "")
        self.assertEqual(
            delivery["actions"], {"start_delivery": True, "record_delivery": False, "revoke_delivery": False}
        )
        self.assertIsNone(delivery["started_at"])
        self.assertApiRefused(NOT_FOUND, self.delivery(self.tester, report))

    def test_a_reader_who_does_not_see_the_customer_gets_no_delivery(self):
        report = self.issue()

        detail = self.answered(self.on_phone(self.report_reader, "GET", f"/test-reports/{report.id}"))

        self.assertIsNone(detail["customer"])
        self.assertIsNone(detail["delivery"])
        self.assertApiRefused(NOT_FOUND, self.delivery(self.report_reader, report))

    def test_the_start_form_proposes_the_request_values_and_the_customer_contacts(self):
        report = self.issue()

        form = self.answered(self.delivery(self.courier, report, "/start"))

        self.assertEqual(form["method"], "in_person")
        self.assertEqual(form["recipient_id"], self.customer.partner_id.id)
        recipients = [recipient["id"] for recipient in form["recipients"]]
        self.assertEqual(recipients[0], self.customer.partner_id.id)
        self.assertIn(self.contact.id, recipients)
        self.assertNotIn(self.stranger.id, recipients)
        by_id = {recipient["id"]: recipient for recipient in form["recipients"]}
        self.assertEqual(
            (by_id[self.contact.id]["email"], by_id[self.contact.id]["emailable"]), ("mai@anphu.example", True)
        )
        self.assertFalse(by_id[self.no_email.id]["emailable"])
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.lab_head, report, "/start"))

    def test_starting_by_post_refuses_wrong_values_and_queues_the_posting_task(self):
        report = self.issue()
        post = {"method": "post", "recipient_id": self.contact.id, "postal_address": ADDRESS}

        self.assertApiRefused(
            ACTION_REFUSED, self.start(self.courier, report, {**post, "recipient_id": self.stranger.id})
        )
        self.assertApiRefused(ACTION_REFUSED, self.start(self.courier, report, {**post, "postal_address": " "}))
        self.assertApiRefused(
            ACTION_REFUSED, self.start(self.courier, report, {"method": "email", "recipient_id": self.no_email.id})
        )
        self.assertApiRefused(INVALID_REQUEST, self.start(self.courier, report, {**post, "method": "other"}))
        self.assertApiRefused(ACTION_REFUSED, self.start(self.lab_head, report, post))
        self.env.invalidate_all()
        self.assertFalse(report.delivery_started_at)

        started = self.answered(self.start(self.courier, report, post))

        self.assertEqual((started["stage"], started["method"], started["note"]), ("posting", "post", ADDRESS))
        self.assertEqual((started["recipient"]["id"], started["started_by"]), (self.contact.id, "Dang Van Hai"))
        self.assertTrue(started["started_at"])
        self.assertEqual(started["start_refusal"], "")
        self.assertFalse(started["actions"]["start_delivery"])
        self.assertApiRefused(ACTION_REFUSED, self.start(self.courier, report, post))
        posting = self.report_tasks(report, "post")
        self.assertEqual(len(posting), 1)
        self.as_person(posting, self.courier).action_claim()
        self.assertEqual(self.task_screen(posting, self.courier)["screen"], "report_delivery")
        starting = self.report_tasks(report, "start_delivery", status="done")
        self.assertEqual(starting._mobile_documents()[starting.id]["screen"], "report_delivery")
        document = self.answered(self.on_phone(self.courier, "GET", f"/documents/{MODEL_TEST_REPORT}/{report.id}"))
        self.assertEqual(document["screen"], "test_report")

    def test_the_claimer_records_a_posted_report_and_revokes_it(self):
        report = self.issue()
        self.answered(
            self.start(
                self.courier, report, {"method": "post", "recipient_id": self.contact.id, "postal_address": ADDRESS}
            )
        )
        record = {"received_by": RECEIVER}

        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.courier, report, "/record", record))
        self.as_person(self.report_tasks(report, "post"), self.courier).action_claim()
        claimed = self.answered(self.delivery(self.courier, report))
        self.assertEqual(claimed["posting_by"], "Dang Van Hai")
        self.assertTrue(claimed["actions"]["record_delivery"])
        self.assertFalse(self.answered(self.delivery(self.second_courier, report))["actions"]["record_delivery"])
        self.assertApiRefused(PERMISSION_DENIED, self.delivery(self.lab_head, report, "/record", record))
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.second_courier, report, "/record", record))
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.courier, report, "/record", {"received_by": " "}))
        later = (fields.Datetime.now() + timedelta(hours=2)).replace(tzinfo=UTC).isoformat()
        self.assertApiRefused(
            ACTION_REFUSED, self.delivery(self.courier, report, "/record", {**record, "delivered_at": later})
        )

        recorded = self.answered(self.delivery(self.courier, report, "/record", record))

        self.assertEqual(
            (recorded["stage"], recorded["received_by"], recorded["delivered_by"]), ("sent", RECEIVER, "Dang Van Hai")
        )
        self.assertTrue(recorded["delivered_at"])
        self.assertEqual(
            recorded["actions"], {"start_delivery": False, "record_delivery": False, "revoke_delivery": True}
        )
        detail = self.answered(self.on_phone(self.courier, "GET", f"/test-reports/{report.id}"))
        self.assertEqual(detail["delivery"]["stage"], "sent")
        self.assertFalse(self.answered(self.delivery(self.second_courier, report))["actions"]["revoke_delivery"])
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.second_courier, report, "/revoke", method="POST"))

        revoked = self.answered(self.delivery(self.courier, report, "/revoke", method="POST"))

        self.assertEqual((revoked["stage"], revoked["delivered_at"], revoked["received_by"]), ("posting", None, ""))
        self.env.invalidate_all()
        self.assertEqual((report.status, self.request.status), ("issued", "reported"))
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.courier, report, "/revoke", method="POST"))

    def test_an_in_person_delivery_keeps_its_pickup_appointment(self):
        report = self.issue()
        tomorrow = (fields.Datetime.now() + timedelta(days=1)).replace(microsecond=0)
        past = (fields.Datetime.now() - timedelta(days=1)).replace(tzinfo=UTC).isoformat()
        body = {"method": "in_person", "recipient_id": self.contact.id, "postal_address": ADDRESS}

        self.assertApiRefused(ACTION_REFUSED, self.start(self.courier, report, {**body, "pickup_at": past}))
        started = self.answered(
            self.start(self.courier, report, {**body, "pickup_at": tomorrow.replace(tzinfo=UTC).isoformat()})
        )
        recorded = self.answered(self.delivery(self.courier, report, "/record", {"received_by": RECEIVER}))

        self.assertEqual(started["stage"], "pickup")
        self.assertEqual(started["pickup_at"], tomorrow.replace(tzinfo=UTC).isoformat())
        self.assertEqual(recorded["stage"], "sent")

    def test_an_email_delivery_is_sent_at_once_and_cannot_be_revoked(self):
        report = self.issue()

        sent = self.answered(self.start(self.courier, report, {"method": "email", "recipient_id": self.contact.id}))

        self.assertEqual((sent["stage"], sent["method"], sent["received_by"]), ("sent", "email", ""))
        self.assertEqual(sent["actions"]["revoke_delivery"], False)
        self.assertApiRefused(ACTION_REFUSED, self.delivery(self.courier, report, "/revoke", method="POST"))
        self.assertFalse(self.report_tasks(report, "post"))
