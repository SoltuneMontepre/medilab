from odoo.exceptions import UserError
from odoo.tests import tagged

from .laboratory_files_case import PASSWORD
from .mobile_phones import PhoneCalls
from .signing_case import SigningCase
from .signing_ready import signing_code
from odoo.addons.sol_laboratory.constants.medilab_mobile import CONFIRMATION_REQUIRED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_JOB_ITEM,
    MODEL_ROLE,
    MODEL_SIGNING_CONFIRMATION,
    MODEL_TASK,
    MODEL_TEST_REPORT,
)
from odoo.addons.sol_laboratory.constants.settings import DIGITAL_SIGNING_PARAMETER
from odoo.addons.sol_laboratory.constants.signing import DIGITAL_SIGNING_JOB, LAB_HEAD_ROLE
from odoo.addons.sol_laboratory.constants.tasks import SIGNING_ACTION
from odoo.addons.sol_laboratory.services import vnpt_smartca_client
from odoo.addons.sol_laboratory.services.signing_confirmation import SigningConfirmationRequired

FALLBACK_AUDIT = "Issued with the MediLab signature of"


def lab_head_level(case):
    """Give the last level of the report chain the lab head role, which the lab head holds; a role keeps its code, so
    the role is found or made rather than recoded."""
    level = case.approval_chain(MODEL_TEST_REPORT, ()).level_ids.sorted("sequence")[-1:]
    roles = case.env[MODEL_ROLE]
    role = roles.search([("code", "=", LAB_HEAD_ROLE)], limit=1) or roles.create(
        {"code": LAB_HEAD_ROLE, "name": "Head of the laboratory"}
    )
    level.role_id = role
    case.lab_head.sudo().role_ids |= role


class FallbackCase(SigningCase):
    """The report chain's level is the lab head role, whose signature goes to VNPT SmartCA first; the lab head's signing
    window is closed."""

    def setUp(self):
        super().setUp()
        lab_head_level(self)
        self.close_window()

    def close_window(self):
        self.lab_head.sudo().signing_confirmed_until = False

    def ready_report(self):
        self.complete()
        report = self.report()
        self.prepare(report)
        return report

    def signing_items(self, report):
        return self.env[MODEL_JOB_ITEM].search(
            [
                ("job_id.key", "=", DIGITAL_SIGNING_JOB),
                ("document_model", "=", report._name),
                ("document_id", "=", report.id),
            ]
        )

    def fallback_entries(self, report):
        return self.env[MODEL_AUDIT_ENTRY].search(
            [
                ("document_model", "=", report._name),
                ("document_id", "=", report.id),
                ("note", "ilike", FALLBACK_AUDIT),
            ]
        )

    def confirm(self, action, code=None):
        step = self.as_person(self.env[MODEL_SIGNING_CONFIRMATION], self.lab_head).browse(action["res_id"])
        step.code = code or signing_code()
        return step.action_confirm()


@tagged("post_install", "-at_install")
class TestReportSigningFallback(FallbackCase):
    def test_the_lab_head_signs_through_smartca_without_a_signing_code(self):
        report = self.ready_report()

        action = self.as_person(report, self.lab_head).action_request_sign()

        self.assertFalse(action)
        self.assertEqual(report.status, "issued")
        self.assertEqual(report.attachment_id, self.digital_signature(report).attachment_id)
        self.assertEqual(len(self.smartca.signings()), 1)

    def test_an_outage_asks_for_a_code_and_issues_the_report_with_the_medilab_signature(self):
        self.smartca.down = True
        report = self.ready_report()

        action = self.as_person(report, self.lab_head).action_request_sign()

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)
        step = self.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"])
        self.assertIn("VNPT SmartCA could not sign", str(step.review_warning))
        self.assertIn("could not be reached", str(step.review_warning))
        self.assertEqual(report.status, "draft")
        self.assertFalse(self.standing_signatures(report))
        self.assertFalse(self.signing_items(report))

        self.confirm(action)

        self.assertEqual((report.status, report.request_id.status), ("issued", "reported"))
        self.assertTrue(report.attachment_id)
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(report.digital_signing_pending)
        self.assertFalse(self.signing_items(report))
        self.assertTrue(self.standing_signatures(report))
        self.assertEqual(len(self.issued_messages(report)), 1)
        entry = self.fallback_entries(report)
        self.assertEqual(len(entry), 1)
        self.assertIn("could not be reached", str(entry.note))
        self.assertIn(self.lab_head.name, str(entry.note))

    def test_an_outage_with_an_open_signing_window_issues_the_report_at_once(self):
        self.smartca.down = True
        report = self.ready_report()
        self.lab_head.sudo().signing_confirmed_until = "2999-01-01 00:00:00"

        self.as_person(report, self.lab_head).action_request_sign()

        self.assertEqual(report.status, "issued")
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.signing_items(report))
        self.assertTrue(self.fallback_entries(report))

    def test_signing_directly_after_an_outage_needs_a_code_and_records_nothing(self):
        self.smartca.down = True
        report = self.ready_report()

        with self.assertRaises(SigningConfirmationRequired):
            self.as_person(report, self.lab_head).action_sign()

        self.assertEqual(report.status, "draft")
        self.assertFalse(self.standing_signatures(report))

    def test_a_smartca_that_recovers_before_the_code_signs_digitally(self):
        self.smartca.down = True
        report = self.ready_report()
        action = self.as_person(report, self.lab_head).action_request_sign()
        self.smartca.down = False

        self.confirm(action)

        self.assertEqual(report.status, "issued")
        self.assertTrue(self.digital_signature(report))
        self.assertFalse(self.fallback_entries(report))

    def test_a_refusal_in_the_app_does_not_fall_back(self):
        self.smartca.refusing = True
        report = self.ready_report()

        action = self.as_person(report, self.lab_head).action_request_sign()

        self.assertFalse(action)
        self.assertEqual(report.status, "pending_signing")
        self.assertEqual(self.signing_items(report).status, "failed")
        self.assertFalse(self.as_person(report, self.lab_head).can_issue_with_signing_code)
        with self.assertRaises(UserError):
            self.as_person(report, self.lab_head).action_issue_with_signing_code()
        self.assertFalse(self.fallback_entries(report))

    def test_a_signing_the_holder_did_not_confirm_in_time_is_queued_and_issued_later_with_a_code(self):
        self.smartca.waiting = True
        self.patch(vnpt_smartca_client, "CONFIRMATION_WAIT", 0)
        report = self.ready_report()

        action = self.as_person(report, self.lab_head).action_request_sign()

        self.assertFalse(action)
        self.assertEqual(report.status, "pending_signing")
        self.assertEqual(self.signing_items(report).status, "pending")
        self.assertFalse(self.fallback_entries(report))

        as_lab_head = self.as_person(report, self.lab_head)
        self.assertTrue(as_lab_head.can_issue_with_signing_code)
        self.assertFalse(self.as_person(report, self.courier).can_issue_with_signing_code)
        with self.assertRaises(UserError):
            self.as_person(report, self.courier).action_issue_with_signing_code()

        action = as_lab_head.action_issue_with_signing_code()
        self.assertEqual(report.status, "pending_signing")
        self.confirm(action)

        self.assertEqual(report.status, "issued")
        self.assertFalse(self.digital_signature(report))
        self.assertEqual(self.signing_items(report).status, "cancelled")
        self.assertIn("did not confirm", str(self.fallback_entries(report).note))
        signings = len(self.smartca.signings())
        self.env.ref("sol_laboratory.scheduled_job_digital_signing_sign")._run_batch()
        self.assertEqual(len(self.smartca.signings()), signings)

    def test_a_stuck_report_issues_at_once_with_an_open_window(self):
        self.smartca.waiting = True
        self.patch(vnpt_smartca_client, "CONFIRMATION_WAIT", 0)
        report = self.ready_report()
        self.as_person(report, self.lab_head).action_request_sign()
        self.lab_head.sudo().signing_confirmed_until = "2999-01-01 00:00:00"

        self.assertTrue(self.as_person(report, self.lab_head).action_issue_with_signing_code())

        self.assertEqual(report.status, "issued")
        self.assertFalse(self.as_person(report, self.lab_head).can_issue_with_signing_code)

    def test_a_stuck_report_keeps_its_signing_task_until_the_signing_code_issues_it(self):
        self.smartca.waiting = True
        self.patch(vnpt_smartca_client, "CONFIRMATION_WAIT", 0)
        report = self.ready_report()
        self.as_person(report, self.lab_head).action_request_sign()
        task = self.env[MODEL_TASK]._system_tasks_of(report, SIGNING_ACTION)

        self.assertEqual((report.status, len(task)), ("pending_signing", 1))
        self.lab_head.sudo().signing_confirmed_until = "2999-01-01 00:00:00"
        self.as_person(report, self.lab_head).action_issue_with_signing_code()

        self.assertEqual((report.status, task.status), ("issued", "done"))


@tagged("post_install", "-at_install")
class TestReportSigningCodeStaysFirst(SigningCase):
    """Signatures outside the lab head's report level ask for the signing code first, as before."""

    def setUp(self):
        super().setUp()
        self.lab_head.sudo().signing_confirmed_until = False

    def test_another_role_at_the_report_level_needs_a_code_first(self):
        self.smartca.down = True
        self.complete()
        report = self.report()
        self.prepare(report)

        action = self.as_person(report, self.lab_head).action_request_sign()

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)
        self.assertFalse(self.env[MODEL_SIGNING_CONFIRMATION].browse(action["res_id"]).review_warning)
        self.assertFalse(self.smartca.signings())
        with self.assertRaises(SigningConfirmationRequired):
            self.as_person(report, self.lab_head).action_sign()

    def test_the_lab_head_needs_a_code_first_while_digital_signing_is_off(self):
        lab_head_level(self)
        self.env["ir.config_parameter"].set_bool(DIGITAL_SIGNING_PARAMETER, False)
        self.complete()
        report = self.report()
        self.prepare(report)

        action = self.as_person(report, self.lab_head).action_request_sign()

        self.assertEqual(action["res_model"], MODEL_SIGNING_CONFIRMATION)
        self.assertEqual(report.status, "draft")

    def test_a_result_still_needs_a_code_first(self):
        lab_head_level(self)
        result = self.enter()
        self.send(result)
        self.head.sudo().signing_confirmed_until = False

        with self.assertRaises(SigningConfirmationRequired):
            self.as_person(result, self.head).action_sign()


@tagged("post_install", "-at_install")
class TestMedilabMobileSigningFallback(FallbackCase, PhoneCalls):
    """The phone's sign route: no code while VNPT SmartCA works, confirmation_required after an outage, and the report
    issued with the MediLab signature once the app sent a code and signed again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.lab_head.user_id.password = PASSWORD

    def sign_on_phone(self, report):
        return self.on_phone(
            self.lab_head,
            "POST",
            f"/test-reports/{report.id}/sign",
            {"confirmed": True, "candidate_id": report.sudo()._candidate().id},
        )

    def test_the_phone_signs_without_a_code_while_smartca_works(self):
        self.smartca.waiting = True
        report = self.ready_report()

        signed = self.answered(self.sign_on_phone(report))

        self.env.invalidate_all()
        self.assertEqual(signed["status"], "pending_signing")
        self.assertIn("smartca", signed)

    def test_an_outage_answers_confirmation_required_then_the_code_issues_the_report(self):
        self.smartca.down = True
        report = self.ready_report()

        self.assertApiRefused(CONFIRMATION_REQUIRED, self.sign_on_phone(report))
        self.env.invalidate_all()
        self.assertEqual(report.status, "draft")
        self.assertFalse(self.standing_signatures(report))

        self.answered(self.confirm_signing(self.lab_head))
        signed = self.answered(self.sign_on_phone(report))

        self.env.invalidate_all()
        self.assertEqual((signed["status"], report.status), ("issued", "issued"))
        self.assertFalse(self.digital_signature(report))
        self.assertFalse(self.signing_items(report))
        self.assertTrue(self.fallback_entries(report))

    def test_a_refusal_on_the_phone_does_not_fall_back(self):
        self.smartca.waiting = True
        report = self.ready_report()
        self.answered(self.sign_on_phone(report))
        self.smartca.refusing = True

        checked = self.answered(self.on_phone(self.lab_head, "POST", f"/test-reports/{report.id}/digital-signing"))

        self.env.invalidate_all()
        self.assertEqual(checked["digital_signing"]["state"], "refused")
        self.assertEqual(report.status, "pending_signing")
        self.assertFalse(self.fallback_entries(report))
