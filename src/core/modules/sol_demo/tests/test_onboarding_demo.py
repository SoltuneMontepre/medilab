from odoo.tests import TransactionCase, tagged
from odoo.tools import file_open

from odoo.addons.sol_onboarding.services.scope_table import read_scope_rows


@tagged("post_install", "-at_install")
class TestOnboardingDemo(TransactionCase):
    def test_the_demo_keeps_the_shipped_sources_on_and_its_own_source_off(self):
        self.assertTrue(self.env.ref("sol_onboarding.onboarding_source_boa").enabled)
        self.assertTrue(self.env.ref("sol_onboarding.onboarding_source_fda_bam").enabled)
        self.assertFalse(self.env.ref("sol_demo.demo_onboarding_source_boa").enabled)

    def test_the_backup_list_reads_as_the_demo_laboratorys_scope(self):
        with file_open("sol_demo/static/demo/vilas_605_scope.pdf", "rb") as backup:
            rows = read_scope_rows(backup.read())

        self.assertGreaterEqual(len(rows), 20)
