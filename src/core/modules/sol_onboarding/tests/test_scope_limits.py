from datetime import datetime
from pathlib import Path

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.modules.module import load_script
from odoo.tests import tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_GROUP,
    MODEL_TEST_PARAMETER,
    MODEL_UNIT_CATEGORY,
)
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SNAPSHOT,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import (
    KIND_CERTIFICATE,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    KIND_TESTING_METHOD,
)
from odoo.addons.sol_onboarding.services.adapters.base import Fetched, StagedValues
from odoo.addons.sol_onboarding.services.scope_limit import unit_key
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase

CERTIFICATE = (KIND_CERTIFICATE, "VILAS 9822")
METHOD_KEY = "VILAS 9822: ZZ 9822-1"
MATERIAL = "Domestic water"
PARAMETERS = (("Magnesium", "Magie", "mg"), ("Calcium", "Canxi", "ca"))
LABELLED = "Magie/Magnesium: 0,20 mg/L Canxi/Calcium: 0,30 mg/L"
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


@tagged("post_install", "-at_install")
class TestScopeLimits(OnboardingCase):
    def setUp(self):
        super().setUp()
        self.collection_run = self.env[MODEL_ONBOARDING_RUN].create({"requested_by_id": self.admin.id})
        fetched = Fetched("https://lab.example/b", "html", b"<p>B</p>", datetime(2026, 10, 21, 8, 0, 0))
        self.snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(self.collection_run, self.source, fetched)

    def stage(self, limit, parameters=PARAMETERS):
        """Stage a scope line of the material whose suggested parameters are the given ones, and return it."""
        items = [
            StagedValues(KIND_CERTIFICATE, CERTIFICATE[1], {"code": CERTIFICATE[1], "issuing_body": "BoA"}, "en_US"),
            StagedValues(KIND_SAMPLE_TYPE, MATERIAL.lower(), {"name": MATERIAL, "name_vi": "Nước sạch"}, "en_US"),
            StagedValues(
                KIND_TESTING_METHOD, METHOD_KEY, {"code": "ZZ 9822-1", "name": "Metals", "field_key": ""}, "en_US"
            ),
            *(
                StagedValues(KIND_TEST_PARAMETER, key, {"name": name, "name_vi": name_vi}, "en_US")
                for name, name_vi, key in parameters
            ),
        ]
        return self.stage_line(items, limit, parameters)

    def stage_line(self, items, limit, parameters=PARAMETERS):
        values = {
            "method_key": METHOD_KEY,
            "sample_type_key": MATERIAL.lower(),
            "test_vi": "",
            "test_name": "Metals",
            "limit": limit,
        }
        line = StagedValues(
            KIND_SCOPE_LINE,
            f"{METHOD_KEY}: {MATERIAL}: Metals",
            values,
            "en_US",
            parent=CERTIFICATE,
            links=tuple((KIND_TEST_PARAMETER, key) for _name, _name_vi, key in parameters),
        )
        staged = self.env[MODEL_ONBOARDING_STAGED_RECORD]._stage(self.snapshot, [*items, line])
        return staged.filtered(lambda record: record.kind == KIND_SCOPE_LINE)

    def rows(self, line):
        return {row.parameter_name: row for row in line.limit_ids}

    def test_labelled_values_go_to_their_parameters(self):
        rows = self.rows(self.stage(LABELLED))
        self.assertEqual(set(rows), {"Magnesium", "Calcium"})
        self.assertEqual((rows["Magnesium"].loq, rows["Magnesium"].unit_text), (0.2, "mg/L"))
        self.assertEqual(rows["Calcium"].loq, 0.3)
        self.assertFalse(rows["Calcium"].lod)
        self.assertFalse(rows["Calcium"].edited)

    def test_a_unit_matches_a_laboratory_unit(self):
        category = self.env[MODEL_UNIT_CATEGORY].create({"name": "Limits concentration"})
        self.env[MODEL_MEASUREMENT_UNIT].create({"name": "MG / l", "category_id": category.id})
        rows = self.rows(self.stage(LABELLED))
        self.assertEqual(unit_key(rows["Magnesium"].unit_id.name), "mg/l")

    def test_an_unlabelled_value_goes_to_every_parameter(self):
        rows = self.rows(self.stage("0,60 mg/kg"))
        self.assertEqual([rows[name].loq for name in ("Magnesium", "Calcium")], [0.6, 0.6])

    def test_a_label_naming_no_parameter_is_ignored(self):
        rows = self.rows(self.stage("Kẽm/Zinc: 0,20 mg/L Canxi/Calcium: 0,30 mg/L"))
        self.assertFalse(rows["Magnesium"].loq)
        self.assertFalse(rows["Magnesium"].unit_text)
        self.assertEqual(rows["Calcium"].loq, 0.3)

    def test_a_sample_type_label_applies_only_to_its_material(self):
        rows = self.rows(self.stage("Nước thải/Waste water: 0,50 mg/L Nước sạch/Domestic water: 0,30 mg/L"))
        self.assertEqual([rows[name].loq for name in ("Magnesium", "Calcium")], [0.3, 0.3])

    def test_a_single_value_goes_to_every_parameter_whatever_its_label(self):
        rows = self.rows(self.stage("Thịt tươi (thịt gà, thịt heo) Raw meat (Chicken, pork) eLOD50: 1.3 CFU/25g"))
        self.assertEqual(
            [(rows[name].lod, rows[name].unit_text) for name in ("Magnesium", "Calcium")], [(1.3, "CFU/25g")] * 2
        )

    def test_an_edited_row_is_kept_when_a_parameter_is_picked(self):
        line = self.stage(LABELLED)
        self.rows(line)["Magnesium"].loq = 0.25
        self.assertTrue(self.rows(line)["Magnesium"].edited)
        group = self.env[MODEL_PARAMETER_GROUP].create({"name": "Limits group"})
        zinc = self.env[MODEL_TEST_PARAMETER].create(
            {"name": "Zinc", "main_group_id": group.id, "group_ids": [group.id]}
        )
        line.extra_parameter_ids = zinc
        rows = self.rows(line)
        self.assertEqual(set(rows), {"Magnesium", "Calcium", "Zinc"})
        self.assertEqual(rows["Magnesium"].loq, 0.25)

    def test_a_removed_parameter_loses_its_row_unless_edited(self):
        line = self.stage(LABELLED)
        magnesium, calcium = (line.parameter_record_ids.filtered(lambda p, n=n: p.name == n) for n, *_ in PARAMETERS)
        self.rows(line)["Magnesium"].loq = 0.25
        line.parameter_record_ids = [Command.unlink(magnesium.id), Command.unlink(calcium.id)]
        self.assertEqual(set(self.rows(line)), {"Magnesium"})

    def test_a_superseding_line_gets_the_edited_rows(self):
        line = self.stage(LABELLED)
        self.rows(line)["Magnesium"].loq = 0.25
        newer = self.stage_line([], "Magie/Magnesium: 0,21 mg/L Canxi/Calcium: 0,31 mg/L")
        self.assertEqual(line.state, "superseded")
        rows = self.rows(newer)
        self.assertEqual((rows["Magnesium"].loq, rows["Magnesium"].edited), (0.25, True))
        self.assertEqual(rows["Calcium"].loq, 0.31)
        self.assertEqual(len(newer.limit_ids), 2)

    def test_a_reader_reads_rows_but_cannot_write_them(self):
        row = self.stage(LABELLED).limit_ids[:1].with_user(self.reader)
        self.assertTrue(row.parameter_name)
        with self.assertRaises(AccessError):
            row.loq = 1.0

    def test_upgrading_gives_the_lines_to_review_their_rows(self):
        line = self.stage(LABELLED)
        self.env.flush_all()
        self.env.cr.execute("DELETE FROM medilab_onboarding_staged_limit")
        self.env.invalidate_all()

        load_script(str(MIGRATIONS / "20.0.1.1.0" / "post-migrate.py"), "staged_limits_post").migrate(
            self.env.cr, "20.0.1.0.0"
        )
        self.env.invalidate_all()

        self.assertEqual(self.rows(line)["Calcium"].loq, 0.3)
        self.assertEqual(len(line.limit_ids), 2)
