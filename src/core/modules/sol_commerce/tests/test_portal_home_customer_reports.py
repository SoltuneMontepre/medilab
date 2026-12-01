from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.sol_laboratory.tests.report_case import ReportCase

DOWNLOADS = "//div[contains(@class, 'o_medilab_home_action_report')]//a/@href"


@tagged("post_install", "-at_install")
class TestPortalHomeCustomerReports(HttpCase, ReportCase):
    """A test report issued in the last week waits on the customer's portal home to be downloaded."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal = cls.portal_user()

    def downloads(self):
        self.authenticate(self.portal.login, self.portal.login)
        return html.fromstring(self.url_open("/my").text).xpath(DOWNLOADS)

    def test_a_newly_issued_report_is_offered_for_download(self):
        self.complete()
        self.sign()

        self.assertEqual(self.downloads(), [f"/my/test-reports/{self.report().id}/download"])

    def test_a_report_issued_more_than_a_week_ago_is_no_longer_waiting(self):
        self.complete()
        self.sign()
        self.report().sudo().issued_at = fields.Datetime.now() - timedelta(days=8)

        self.assertEqual(self.downloads(), [])
