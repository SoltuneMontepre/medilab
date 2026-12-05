from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_onboarding.constants.models import MODEL_ONBOARDING_SOURCE


@tagged("post_install", "-at_install")
class TestOnboardingDemo(TransactionCase):
    def test_the_demo_keeps_the_shipped_sources_on_and_its_own_source_off(self):
        self.assertTrue(self.env.ref("sol_onboarding.onboarding_source_boa").enabled)
        self.assertTrue(self.env.ref("sol_onboarding.onboarding_source_fda_bam").enabled)
        self.assertFalse(self.env.ref("sol_demo.demo_onboarding_source_boa").enabled)
