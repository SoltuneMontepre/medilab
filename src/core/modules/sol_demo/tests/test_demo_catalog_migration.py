from pathlib import Path

from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id

PRE_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.55.0" / "pre-migrate.py"
EARLIER_VERSION = "20.0.1.48.0"


@tagged("post_install", "-at_install")
class TestDemoCatalogMigration(TransactionCase):
    def _migrate(self):
        self.assertTrue(PRE_MIGRATE.is_file(), "The demo catalog upgrade migration must exist.")
        load_script(str(PRE_MIGRATE), "demo_catalog_pre").migrate(self.env.cr, EARLIER_VERSION)
        self.env.invalidate_all()

    def _xml_id(self, record, name):
        self.env["ir.model.data"].create(
            {"module": "sol_demo", "name": name, "model": record._name, "res_id": record.id, "noupdate": True}
        )

    def test_upgrade_leaves_a_database_of_the_current_catalog_as_it_is(self):
        colony = reference_as(self.env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_coliforms_colony")
        applicabilities = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].search_count([])
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].search_count([])

        self._migrate()

        self.assertEqual(self.env.ref("sol_demo.demo_parameter_method_coliforms_colony"), colony)
        self.assertTrue(colony.active)
        self.assertEqual(self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].search_count([]), applicabilities)
        self.assertEqual(self.env[MODEL_SAMPLING_REQUIREMENT].search_count([]), requirements)

    def test_upgrade_removes_the_earlier_records_and_restores_what_the_earlier_demo_archived(self):
        current = reference_as(
            self.env[MODEL_SAMPLING_REQUIREMENT], "sol_demo.demo_sampling_requirement_membrane_bottled_water"
        )
        earlier = current.copy({"sample_type_id": self.env.ref("sol_demo.demo_sample_type_cabbage").id})
        self._xml_id(earlier, "demo_sampling_requirement_e_coli_membrane_bottled_water")
        mercury = reference_as(self.env[MODEL_TEST_PARAMETER], "sol_demo.demo_test_parameter_mercury")
        # The current catalog uses mercury, so only the earlier demo's state archives it.
        self.env.cr.execute("UPDATE medilab_test_parameter SET active = FALSE WHERE id = %s", (mercury.id,))
        self.env.invalidate_all()

        self._migrate()

        self.assertFalse(earlier.exists())
        self.assertTrue(current.exists())
        self.assertTrue(mercury.active)

    def test_upgrade_leaves_the_earlier_archived_colony_count_behind_for_the_current_one(self):
        colony = reference_as(self.env[MODEL_PARAMETER_METHOD], "sol_demo.demo_parameter_method_coliforms_colony")
        earlier = colony.copy({"active": False, "applicability_ids": []})
        self.env["ir.model.data"].search(
            [("module", "=", "sol_demo"), ("name", "=", "demo_parameter_method_coliforms_colony")]
        ).res_id = persisted_id(earlier)
        self.env.flush_all()
        self.env.transaction.invalidate_ormcache()

        self._migrate()

        self.assertFalse(self.env.ref("sol_demo.demo_parameter_method_coliforms_colony", raise_if_not_found=False))
        self.assertFalse(earlier.active)
        self.assertTrue(colony.active)
