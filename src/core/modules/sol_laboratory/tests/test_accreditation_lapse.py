from datetime import timedelta

from odoo.exceptions import UserError
from odoo.tests import tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_RISK_ASSESSMENT,
    MODEL_TEST_REPORT,
)


@tagged("post_install", "-at_install")
class TestAccreditationLapse(ReportCase):
    """VILAS 9001 accredited the case's lead test until yesterday and its renewal is pending; quality assurance
    approves the risk assessment of the lapse once VILAS 9002 renews it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Certificate = cls.env[MODEL_ACCREDITATION_CERTIFICATE]
        cls.today = Certificate._laboratory_today()
        cls.lapsed = Certificate.create(
            {
                "code": "VILAS 9001",
                "valid_from": cls.today - timedelta(days=400),
                "valid_until": cls.today - timedelta(days=1),
                "renewal_pending": True,
                "scope_line_ids": [cls.scope_line(cls.method, cls.parameter, cls.sample_type)],
            }
        )
        cls.quality = cls.create_person(
            "Tran Thi Lan",
            login="lan.tran",
            permissions=(
                "accreditation_risk_assessment.create.all",
                "accreditation_risk_assessment.edit.all",
                "accreditation_risk_assessment.sign.all",
            ),
        )
        cls.writer = cls.create_person(
            "Phan Van Nam",
            login="nam.phan",
            permissions=("accreditation_risk_assessment.create.all", "accreditation_risk_assessment.edit.all"),
        )

    def renew(self, valid_from=None):
        return self.env[MODEL_ACCREDITATION_CERTIFICATE].create(
            {
                "code": "VILAS 9002",
                "valid_from": valid_from or self.today,
                "valid_until": self.today + timedelta(days=1000),
                "scope_line_ids": [self.scope_line(self.method, self.parameter, self.sample_type)],
            }
        )

    def assessment(self, renewed=None, person=None):
        return self.as_person(self.env[MODEL_ACCREDITATION_RISK_ASSESSMENT], person or self.writer).create(
            {
                "lapsed_certificate_id": self.lapsed.id,
                "renewed_certificate_id": renewed.id if renewed else False,
                "assessment": "Proficiency testing and controls during the lapse were within limits.",
            }
        )

    def issue(self):
        self.complete()
        self.sign()
        report = self.report()
        self.assertEqual(report.status, "issued")
        return report

    def test_a_pending_renewal_keeps_the_test_open_but_not_accredited(self):
        self.assertEqual(self.test.lapsed_certificate_id, self.lapsed)
        self.assertFalse(self.test.outside_accreditation)
        self.assertFalse(self.test.accreditation_locked)
        self.assertFalse(self.test.is_accredited)
        standards = self.test._standards()
        self.assertEqual(standards["accreditation"], "lapsed")
        self.assertEqual([certificate["code"] for certificate in standards["certificates"]], ["VILAS 9001"])
        self.assertTrue(any("renewal is pending" in warning for warning in standards["warnings"]))

    def test_without_renewal_pending_the_expiry_locks_the_test(self):
        self.lapsed.renewal_pending = False
        self.assertFalse(self.test.lapsed_certificate_id)
        self.assertTrue(self.test.accreditation_locked)

    def test_a_result_entered_during_the_lapse_holds_its_issued_report(self):
        report = self.issue()
        self.assertEqual(self.test.result_ids.lapsed_certificate_id, self.lapsed)
        self.assertTrue(report.withheld_for_accreditation)
        self.assertEqual(report.delivery_stage, "held_accreditation")
        self.assertFalse(self.issued_messages(report))
        self.assertIn("is held", report._start_delivery_refusal())
        with self.assertRaises(UserError):
            self.start_delivery(report)
        portal = self.portal_user()
        self.assertFalse(self.env[MODEL_TEST_REPORT].search(self.env[MODEL_TEST_REPORT]._portal_domain(portal)))
        self.assertEqual(self.env[MODEL_TEST_REPORT].search([("withheld_for_accreditation", "=", True)]), report)
        assessment = self.assessment().with_env(self.env)
        self.assertEqual(assessment.held_report_ids, report)
        self.assertEqual(assessment.held_report_count, 1)

    def test_approval_waits_for_a_valid_renewed_certificate(self):
        self.issue()
        with self.assertRaisesRegex(UserError, "Choose the certificate"):
            self.as_person(self.assessment(), self.quality).action_approve()
        tomorrow = self.renew(valid_from=self.today + timedelta(days=1))
        with self.assertRaisesRegex(UserError, "not valid today"):
            self.as_person(self.assessment(tomorrow), self.quality).action_approve()

    def test_only_an_accreditation_renews_a_lapsed_accreditation(self):
        registration = self.renew()
        registration.kind = "testing_registration"

        with self.assertRaisesRegex(UserError, "is not an accreditation"):
            self.as_person(self.assessment(registration), self.quality).action_approve()
        self.assertTrue(self.lapsed.renewal_pending)

    def test_a_new_assessment_holds_nothing_until_a_certificate_is_chosen(self):
        assessment = self.env[MODEL_ACCREDITATION_RISK_ASSESSMENT].new({})
        self.assertFalse(assessment.held_report_ids)
        self.assertEqual(assessment.held_report_count, 0)

    def test_only_a_role_that_may_approve_approves(self):
        assessment = self.assessment(self.renew())
        self.assertFalse(assessment.can_approve)
        with self.assertRaisesRegex(UserError, "may not approve"):
            assessment.action_approve()

    def test_approving_releases_the_report_and_ends_the_lapse(self):
        report = self.issue()
        assessment = self.as_person(self.assessment(self.renew()), self.quality)
        self.assertTrue(assessment.can_approve)
        assessment.action_approve()
        self.assertEqual(assessment.status, "approved")
        self.assertEqual(assessment.approved_by_id, self.quality)
        self.assertFalse(self.lapsed.renewal_pending)
        self.assertFalse(report.withheld_for_accreditation)
        self.assertEqual(report.delivery_stage, "waiting")
        self.assertEqual(len(self.issued_messages(report)), 1)
        self.start_delivery(report, method="in_person")
        with self.assertRaises(UserError):
            assessment.write({"assessment": "Changed after approval."})

    def test_a_result_entered_before_the_lapse_is_not_held(self):
        self.lapsed.write({"valid_until": self.today + timedelta(days=30), "renewal_pending": False})
        self.assertFalse(self.test.lapsed_certificate_id)
        self.assertFalse(self.test.accreditation_locked)
        self.complete()
        self.lapsed.write({"valid_until": self.today - timedelta(days=1), "renewal_pending": True})
        self.sign()
        report = self.report()
        self.assertFalse(self.test.result_ids.lapsed_certificate_id)
        self.assertFalse(report.withheld_for_accreditation)
        self.assertEqual(len(self.issued_messages(report)), 1)
