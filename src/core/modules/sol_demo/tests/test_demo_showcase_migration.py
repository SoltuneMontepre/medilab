from pathlib import Path

from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_demo.demo_outsourcing_showcase import SHOWCASE_REQUEST
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_IR_MODEL_DATA,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_TEST_REQUEST,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.78.0" / "post-migrate.py"
# The xml ids of the outsourcing request and of its draft result's files, which a database installed before them lacks.
SHOWCASE_XML_IDS = (
    "demo_test_request_outsourcing_showcase",
    "demo_sample_outsourcing_%",
    "demo_sample_test_outsourcing_%",
    "demo_test_result_outsourcing_draft",
    "demo_laboratory_file_outsourcing_draft_%",
    "demo_laboratory_file_version_outsourcing_draft_%",
)


@tagged("post_install", "-at_install")
class TestDemoShowcaseMigration(TransactionCase):
    def migration(self):
        self.assertTrue(POST_MIGRATE.is_file(), "The demo outsourcing upgrade migration must exist.")
        return load_script(str(POST_MIGRATE), "demo_outsourcing_post")

    def counts(self):
        return (
            self.env[MODEL_TEST_REQUEST].search_count([]),
            self.env[MODEL_LABORATORY_FILE_VERSION].sudo().search_count([]),
        )

    def forget_showcase(self):
        """Drop the xml ids of the outsourcing request and its files, as on a database installed before them; their
        records stay, as records people made since."""
        records = self.env[MODEL_IR_MODEL_DATA].search(
            Domain("module", "=", "sol_demo") & Domain.OR(Domain("name", "=like", name) for name in SHOWCASE_XML_IDS)
        )
        self.assertTrue(records)
        records.unlink()
        self.env.invalidate_all()

    def test_upgrade_seeds_the_outsourcing_request_once_and_leaves_existing_records(self):
        old = reference_as(self.env[MODEL_TEST_REQUEST], SHOWCASE_REQUEST)
        old_tests = {test: test.status for test in old.sample_ids.test_ids}
        self.forget_showcase()
        requests, versions = self.counts()

        migration = self.migration()
        migration.migrate(self.env.cr, "20.0.1.77.0")
        self.env.invalidate_all()
        seeded = self.counts()
        migration.migrate(self.env.cr, "20.0.1.77.0")
        self.env.invalidate_all()

        new = reference_as(self.env[MODEL_TEST_REQUEST], SHOWCASE_REQUEST)
        self.assertNotEqual(new, old)
        self.assertEqual(len(new.sample_ids), 4)
        self.assertEqual(seeded[0], requests + 1)
        # The draft result's three files, when the bucket answers; the subcontractor's file is on its dispatch already.
        self.assertIn(seeded[1] - versions, (0, 3))
        self.assertEqual(self.counts(), seeded)
        self.assertEqual({test: test.status for test in old.sample_ids.test_ids}, old_tests)

    def test_a_scenario_the_database_refuses_is_skipped(self):
        self.forget_showcase()
        requests, _versions = self.counts()
        migration = self.migration()

        def seed_outsourcing_showcase(_env):
            raise UserError("A record this scenario builds on was changed.")

        migration.seed_outsourcing_showcase = seed_outsourcing_showcase
        with self.assertLogs(migration.__name__, "WARNING") as logs:
            migration.migrate(self.env.cr, "20.0.1.77.0")

        self.assertIn("seed_outsourcing_showcase was skipped", logs.output[0])
        self.assertEqual(self.counts()[0], requests)
        self.assertFalse(self.env.ref(SHOWCASE_REQUEST, raise_if_not_found=False))
