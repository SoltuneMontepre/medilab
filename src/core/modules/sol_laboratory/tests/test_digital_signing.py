from datetime import datetime

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .signing_case import CREDENTIAL, SigningCase, self_signed
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_JOB_ITEM,
    MODEL_SIGNING_CERTIFICATE,
)
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REPORT_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import dynamic_model
from odoo.addons.sol_laboratory.services.pdf_signing import check_pdf
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

SIGNING_JOB = "sol_laboratory.scheduled_job_digital_signing_sign"


@tagged("post_install", "-at_install")
class TestDigitalSigning(SigningCase):
    def print_pdf(self, report, person=None):
        printing = self.env["ir.actions.report"]
        if person:
            printing = self.as_person(printing, person)
        return printing._render_qweb_pdf(TEST_REPORT_REPORT, report.ids)[0]

    def html(self, report):
        return self.env["ir.actions.report"]._render_qweb_html(TEST_REPORT_REPORT, report.ids)[0].decode()

    def signing_items(self, report):
        return self.env[MODEL_JOB_ITEM].search(
            [
                ("job_id", "=", self.env.ref(SIGNING_JOB).id),
                ("document_model", "=", report._name),
                ("document_id", "=", report.id),
            ]
        )

    def test_issuing_a_report_stores_the_pdf_smartca_signed_with_the_laboratory_certificate(self):
        report = self.issue()

        signature = self.digital_signature(report)
        self.assertEqual(report.attachment_id, signature.attachment_id)
        self.assertEqual(report.attachment_id.name, f"{assert_instance(report.code, str).replace('/', '-')}.pdf")
        self.assertEqual(signature.certificate_id.credential_id, CREDENTIAL)
        self.assertEqual(signature.document_version, report.document_version)
        check = check_pdf(bytes(report.attachment_id.raw))
        if check is None:
            self.fail("The stored PDF carries no digital signature.")
        self.assertTrue(check.signature_valid and check.whole_file)
        self.assertEqual(check.certificate, self.der)
        self.assertEqual(self.smartca.signings()[0][1]["serial_number"], CREDENTIAL)
        self.assertEqual(report.digital_signature_id, signature)
        self.assertEqual(report.digital_signed_at, signature.signed_at)
        self.assertFalse(report.digital_signing_pending)
        self.assertEqual(len(self.issued_messages(report)), 1)
        entries = self.env[MODEL_AUDIT_ENTRY].search(
            [("document_model", "=", report._name), ("document_id", "=", report.id), ("action", "=", "integration")]
        )
        self.assertIn(signature.certificate_id.name, (entries.note or ""))

    def test_signed_timestamp_tracks_signature_state_and_related_updates(self):
        self.complete()
        report = self.report()
        self.assertFalse(report.digital_signature_id)
        self.assertFalse(report.digital_signed_at)
        self.assertIn(report, dynamic_model(self.env, report._name).search([("digital_signature_id", "=", False)]))

        self.sign(report)
        self.print_pdf(report)
        report.invalidate_recordset(["digital_signature_id", "digital_signed_at"])
        signature = report.digital_signature_id
        self.assertTrue(signature)
        self.assertEqual(report.digital_signed_at, signature.signed_at)
        self.assertEqual(
            dynamic_model(self.env, report._name).search([("digital_signature_id", "=", signature.id)]), report
        )
        self.assertEqual(
            dynamic_model(self.env, report._name).search([("digital_signature_id", "in", [signature.id])]), report
        )
        self.assertIn(report, dynamic_model(self.env, report._name).search([("digital_signature_id", "!=", False)]))
        self.assertNotIn(
            report, dynamic_model(self.env, report._name).search([("digital_signature_id", "not in", [signature.id])])
        )

        changed_at = fields.Datetime.subtract(assert_instance(signature.signed_at, datetime), minutes=1)
        signature.sudo().write({"signed_at": changed_at})

        self.assertEqual(report.digital_signed_at, changed_at)
        self.assertEqual(signature.document_version, report.document_version)

    def test_printing_a_fully_signed_report_returns_its_signed_pdf_every_time_without_an_extra_step(self):
        report = self.issue()

        first = self.print_pdf(report, self.courier)
        second = self.print_pdf(report, self.courier)

        self.assertEqual(first, bytes(report.attachment_id.raw))
        self.assertEqual(second, first)
        self.assertEqual(len(self.smartca.signings()), 1)

    def test_a_report_under_approval_prints_as_an_unsigned_marked_draft(self):
        self.complete()
        report = self.report()

        pdf = self.print_pdf(report, self.lab_head)

        self.assertIsNone(check_pdf(pdf))
        self.assertIn("Draft, not digitally signed", self.html(report))
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.smartca.signings())

    def test_a_signed_report_prints_the_verification_address_and_no_draft_mark(self):
        report = self.issue()

        printed = self.html(report)

        self.assertNotIn("Draft, not digitally signed", printed)
        self.assertIn(f"{report.get_base_url()}/verify", printed)

    def test_without_digital_signing_an_issued_report_keeps_an_unsigned_pdf_without_the_draft_mark(self):
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)

        report = self.issue()

        self.assertTrue(report.attachment_id)
        self.assertIsNone(check_pdf(bytes(report.attachment_id.raw)))
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(report.digital_signing_pending)
        printed = self.html(report)
        self.assertNotIn("Draft, not digitally signed", printed)
        self.assertNotIn("/verify", printed)
        self.assertEqual(len(self.issued_messages(report)), 1)

    def test_a_report_issued_while_digital_signing_was_off_keeps_its_pdf_once_it_is_on(self):
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)
        report = self.issue()
        stored = bytes(report.attachment_id.raw)
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, True)
        report.invalidate_recordset()

        self.assertFalse(report.digital_signing_pending)
        pdf = self.print_pdf(report, self.courier)

        self.assertEqual(pdf, stored)
        self.assertIsNone(check_pdf(pdf))
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.smartca.signings())
        self.assertEqual(len(self.issued_messages(report)), 1)

    def test_a_provider_outage_leaves_the_report_unsigned_and_the_job_signs_it_later(self):
        self.smartca.down = True

        report = self.issue()

        self.assertEqual((report.status, report.request_id.status), ("pending_signing", "completed"))
        self.assertTrue(report.code)
        self.assertFalse(report.attachment_id)
        self.assertTrue(report.digital_signing_pending)
        self.assertTrue(self.standing_signatures(report))
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.issued_messages(report))
        self.assertEqual(self.signing_items(report).status, "pending")
        self.assertNotIn(report, self.waiting_for("to_deliver"))
        with self.assertRaises(UserError):
            self.as_person(report, self.courier).action_record_delivery("Mai Thi Lan")
        with self.assertRaises(UserError):
            self.print_pdf(report, self.courier)

        self.smartca.down = False
        self.env.ref(SIGNING_JOB)._run_batch()

        self.assertEqual(self.signing_items(report).status, "done")
        self.assertEqual((report.status, report.request_id.status), ("issued", "reported"))
        self.assertEqual(report.attachment_id, self.digital_signature(report).attachment_id)
        self.assertFalse(report.digital_signing_pending)
        self.assertEqual(len(self.issued_messages(report)), 1)
        self.assertEqual(report.delivery_stage, "waiting")

    def test_a_signature_the_certificate_does_not_verify_is_not_stored(self):
        self.smartca.signing_key, _der = self_signed("Someone Else", 365)

        report = self.issue()

        self.assertFalse(self.digital_signature(report))
        self.assertFalse(report.attachment_id)
        self.assertTrue(report.digital_signing_pending)
        self.assertEqual(self.signing_items(report).status, "pending")

    def test_the_signing_job_retries_while_smartca_is_down(self):
        self.smartca.down = True
        report = self.issue()

        self.env.ref(SIGNING_JOB)._run_batch()

        item = self.signing_items(report)
        self.assertEqual((item.status, item.attempts), ("pending", 1))
        self.assertIn("could not be reached", (item.last_error or ""))
        self.assertTrue(report.digital_signing_pending)

    def test_a_person_retries_the_signing_by_hand(self):
        self.smartca.down = True
        report = self.issue()
        retry = self.as_person(report, self.courier).action_retry_digital_signing

        with self.assertRaises(UserError):
            retry()
        self.smartca.down = False
        retry()

        self.assertTrue(self.digital_signature(report))
        self.assertTrue(report.attachment_id)
        with self.assertRaises(UserError):
            retry()

    def test_an_expired_certificate_stops_digital_signing(self):
        self.complete()
        certificates = self.env[MODEL_SIGNING_CERTIFICATE]
        certificates._refresh()
        certificates.search([]).write({"status": "expired"})

        report = self.report()
        self.sign(report)

        self.assertTrue(report.digital_signing_pending)
        self.assertFalse(self.smartca.signings())

    def test_a_successful_retry_signs_the_reviewed_pdf_and_issues_it_once(self):
        self.smartca.down = True
        report = self.issue()
        candidate = report.candidate_ids
        self.renders.clear()
        self.smartca.down = False

        self.as_person(report, self.courier).action_retry_digital_signing()
        self.env.ref(SIGNING_JOB)._run_batch()

        self.assertFalse(self.renders)
        self.assertEqual(len(self.smartca.signings()), 1)
        self.assertEqual((report.status, candidate.status), ("issued", "issued"))
        self.assertEqual(report.code, candidate.report_number)
        self.assertEqual(self.standing_signatures(report).document_hash, candidate.sha256)
        self.assertEqual(len(self.issued_messages(report)), 1)

    def test_a_withdrawn_approval_stops_the_pending_signing(self):
        self.smartca.down = True
        report = self.issue()
        self.as_person(report, self.lab_head).action_withdraw()
        self.smartca.down = False

        self.env.ref(SIGNING_JOB)._run_batch()

        self.assertEqual(report.status, "draft")
        self.assertFalse(report.digital_signing_pending)
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.smartca.signings())
        self.assertFalse(self.issued_messages(report))
        with self.assertRaises(UserError):
            self.as_person(report, self.courier).action_retry_digital_signing()

        self.sign(report)

        self.assertEqual(report.status, "issued")
        self.assertEqual(len(self.issued_messages(report)), 1)

    def test_a_pending_report_whose_pdf_is_out_of_date_is_not_issued(self):
        self.smartca.down = True
        report = self.issue()
        self.customer.name = "An Phu Water Joint Stock Company"
        self.smartca.down = False

        self.env.ref(SIGNING_JOB)._run_batch()

        self.assertEqual(report.status, "pending_signing")
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.smartca.signings())
        self.assertFalse(self.issued_messages(report))
        with self.assertRaises(UserError):
            self.as_person(report, self.courier).action_retry_digital_signing()

    def refusal(self, call):
        """The error a call that meets a refusal shows. Odoo's assertRaises rolls back the separate transaction that
        records the refusal, so the error is caught here."""
        refusal = None
        with self.registry_test_mode():
            try:
                call()
            except UserError as error:
                refusal = error
        if refusal is None:
            self.fail("The call did not fail.")
        self.env.invalidate_all()
        return str(refusal)

    def refused_activity(self, report):
        job = self.env.ref(SIGNING_JOB)
        return self.env["mail.activity"].search(
            [
                ("res_model", "=", job._name),
                ("res_id", "=", job.id),
                ("summary", "like", self.signing_items(report).item_key),
            ]
        )

    def test_the_app_shows_the_report_number_and_its_customer(self):
        report = self.issue()

        description = self.smartca.signings()[0][1]["transaction_desc"]
        self.assertEqual(description, f"{report.code} – {self.customer.name}")
        self.customer.name = "Công ty " + "Nước Uống Sạch " * 10
        description = assert_instance(report._digital_signing_description(), str)
        self.assertEqual(len(description), 100)
        self.assertTrue(description.startswith(f"{report.code} – Công ty Nước Uống Sạch"))
        self.assertTrue(description.endswith("…"))

    def test_a_refused_signing_is_not_retried_by_the_job(self):
        self.smartca.refusing = True

        report = self.issue()

        item = self.signing_items(report)
        self.assertEqual((item.status, item.attempts), ("failed", 1))
        self.assertIn("refused", item.last_error or "")
        self.assertEqual(report.status, "pending_signing")
        self.assertTrue(report.digital_signing_pending)
        self.assertTrue(self.refused_activity(report))
        self.env.ref(SIGNING_JOB)._run_batch()
        self.assertEqual(len(self.smartca.signings()), 1)
        self.assertEqual(item.status, "failed")

    def test_the_job_gives_up_at_once_when_the_holder_refuses(self):
        self.smartca.down = True
        report = self.issue()
        self.smartca.down = False
        self.smartca.refusing = True

        self.env.ref(SIGNING_JOB)._run_batch()

        item = self.signing_items(report)
        self.assertEqual((item.status, item.attempts), ("failed", 1))
        self.assertTrue(self.refused_activity(report))
        self.assertEqual(len(self.smartca.signings()), 1)
        self.assertTrue(report.digital_signing_pending)

    def test_a_refusal_while_printing_stops_the_queued_signing(self):
        self.smartca.down = True
        report = self.issue()
        self.smartca.down = False
        self.smartca.refusing = True

        self.assertIn("refused", self.refusal(lambda: self.print_pdf(report, self.courier)))

        self.assertEqual(self.signing_items(report).status, "failed")
        self.env.ref(SIGNING_JOB)._run_batch()
        self.assertEqual(len(self.smartca.signings()), 1)

    def test_a_person_retries_a_refused_signing_by_hand(self):
        self.smartca.refusing = True
        report = self.issue()
        retry = self.as_person(report, self.courier).action_retry_digital_signing

        self.assertIn("refused", self.refusal(retry))
        self.assertEqual((self.signing_items(report).status, self.signing_items(report).attempts), ("failed", 2))
        self.smartca.refusing = False
        retry()

        self.assertEqual(len(self.smartca.signings()), 3)
        self.assertEqual(report.status, "issued")
        self.assertEqual(report.attachment_id, self.digital_signature(report).attachment_id)
        self.assertEqual(len(self.issued_messages(report)), 1)
