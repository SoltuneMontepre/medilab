from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.settings import SIGNING_CONFIRMATION_PARAMETER

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.106.0" / "post-migrate.py"


@tagged("post_install", "-at_install")
class TestSigningConfirmationHoursMigration(TransactionCase):
    """The signing confirmation in minutes an installation kept is removed, and its hours are not touched."""

    def test_the_minutes_kept_are_removed(self):
        migration = load_script(str(POST_MIGRATE), "post_migrate")
        parameters = self.env["ir.config_parameter"]
        parameters.set_int(migration.MINUTES_PARAMETER, 30)
        parameters.set_int(SIGNING_CONFIRMATION_PARAMETER, 8)

        migration.migrate(self.env.cr, "20.0.1.103.0")

        self.assertFalse(parameters.search_count([("key", "=", migration.MINUTES_PARAMETER)]))
        self.assertEqual(parameters.get_int(SIGNING_CONFIRMATION_PARAMETER), 8)
