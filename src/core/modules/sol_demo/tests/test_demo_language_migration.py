from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.84.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestDemoLanguageMigration(TransactionCase):
    def test_upgrade_gives_the_demo_users_left_in_english_vietnamese(self):
        tester = self.env.ref("sol_demo.demo_res_users_tester")
        customer = self.env.ref("sol_demo.demo_res_users_customer")
        (tester | customer).partner_id.write({"lang": "en_US"})

        load_script(str(MIGRATION), "demo_language_post").migrate(self.env.cr, "20.0.1.83.0")

        self.assertEqual((tester | customer).mapped("lang"), ["vi_VN", "vi_VN"])
