from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .report_case import ReportCase
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE


@tagged("post_install", "-at_install")
class TestTestReportBasis(ReportCase):
    def expire(self, days=1):
        """The sample's regulation, whose last valid day was the given number of days ago."""
        regulation = self.sample.regulation_id
        regulation.valid_until = self.env[MODEL_SAMPLE]._company_today() - timedelta(days=days)
        return regulation

    def test_a_regulation_in_force_needs_no_confirmation(self):
        self.complete()
        report = self.report()

        self.assertFalse(report.basis_unconfirmed)
        self.sign(report)

        self.assertEqual(report.status, "issued")
        self.assertFalse(report.basis_confirmed_by_id)

    def test_a_regulation_that_expired_during_testing_is_confirmed_before_signing(self):
        self.complete()
        regulation = self.expire()
        report = self.report()

        self.assertTrue(report.basis_unconfirmed)
        self.assertEqual(report.expired_regulation_ids, regulation)
        with self.assertRaisesRegex(UserError, f"{regulation.code} is no longer in force; the lab head confirms it"):
            self.sign(report)
        self.assertIn(report.status, ("draft", "signing"))

        self.as_person(report, self.lab_head).action_confirm_basis()

        self.assertEqual(report.basis_confirmed_by_id, self.lab_head)
        self.assertTrue(report.basis_confirmed_at)
        self.assertFalse(report.basis_unconfirmed)
        self.available_template(report.language or "en_US")
        self.prepare(report)
        self.sign(report)
        self.assertEqual(report.status, "issued")
        self.assertEqual(self.sample.regulation_id, regulation)

    def test_a_regulation_that_expires_after_the_confirmation_is_confirmed_again(self):
        self.complete()
        self.expire()
        report = self.report()
        self.as_person(report, self.lab_head).action_confirm_basis()
        report.sudo().basis_confirmed_at = fields.Datetime.now() - timedelta(days=7)

        self.expire(days=3)

        self.assertTrue(report.basis_unconfirmed)
        with self.assertRaises(UserError):
            self.sign(report)

    def test_only_who_signs_reports_confirms_the_basis(self):
        self.complete()
        self.expire()
        report = self.report()

        with self.assertRaises(AccessError):
            self.as_person(report, self.courier).action_confirm_basis()
        self.assertTrue(report.basis_unconfirmed)

    def test_a_report_without_an_expired_regulation_has_nothing_to_confirm(self):
        self.complete()

        with self.assertRaisesRegex(UserError, "has no expired regulation waiting for confirmation"):
            self.as_person(self.report(), self.lab_head).action_confirm_basis()
