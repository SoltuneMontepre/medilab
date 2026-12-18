from datetime import timedelta

from freezegun import freeze_time

from odoo.fields import Command
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_MEASUREMENT_UNIT,
    MODEL_REGULATION,
    MODEL_SAMPLE_TYPE,
    MODEL_TESTING_METHOD_STEP,
)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestSampleTestStandards(SchedulingCase):
    """The case's lead test on bottled water is accredited by VILAS 9001 and compared with a regulation whose maximum
    for lead on bottled water is 0.01 mg/g."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Certificate = cls.env[MODEL_ACCREDITATION_CERTIFICATE]
        cls.certificate = Certificate.create(
            {
                "code": "VILAS 9001",
                "valid_until": Certificate._laboratory_today() + timedelta(days=30),
                "scope_line_ids": [cls.scope_line(cls.method, cls.parameter, cls.sample_type)],
            }
        )
        cls.mineral_water = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Mineral water"})
        cls.regulation = cls.env[MODEL_REGULATION].create(
            {
                "code": "QCVN 6-1:2010/BYT",
                "name": "Bottled drinking water",
                "sample_type_ids": [Command.set((cls.sample_type | cls.mineral_water).ids)],
                "limit_ids": [
                    Command.create(
                        {
                            "parameter_id": cls.parameter.id,
                            "sample_type_id": cls.sample_type.id,
                            "unit_id": cls.unit.id,
                            "max_set": True,
                            "max_value": 0.01,
                            "decimals": 3,
                        }
                    )
                ],
            }
        )
        cls.sample.regulation_id = cls.regulation
        cls.applicability.write({"lod": 0.001, "loq": 0.005})
        cls.env[MODEL_TESTING_METHOD_STEP].create(
            {"method_id": cls.method.id, "sequence": 1, "duration_minutes": 30, "instruction": "Digest the sample."}
        )

    def standards(self, test=None):
        return (test or self.test)._standards()

    def test_panel_shows_the_method_certificate_regulation_and_limits(self):
        standards = self.standards()
        self.assertEqual(standards["method_code"], "TCVN 8126:2009")
        self.assertEqual(standards["accreditation"], "accredited")
        self.assertEqual([certificate["code"] for certificate in standards["certificates"]], ["VILAS 9001"])
        self.assertEqual(standards["regulation_code"], "QCVN 6-1:2010/BYT")
        self.assertEqual(standards["limit"], "≤ 0.010 mg/g")
        self.assertEqual(standards["lod"], "0.001 mg/g")
        self.assertEqual(standards["loq"], "0.005 mg/g")
        self.assertEqual(standards["warnings"], [])
        self.assertIn("VILAS 9001", str(self.test.standards_html))
        self.assertIn("/odoo/regulations/", str(self.test.standards_html))

    def test_loq_above_the_maximum_warns(self):
        self.applicability.loq = 0.02
        (warning,) = self.standards()["warnings"]
        self.assertIn("LOQ", warning)
        self.assertIn("cannot show a result below the limit", warning)

    def test_loq_in_a_smaller_unit_converts_before_comparing(self):
        micrograms = self.env[MODEL_MEASUREMENT_UNIT].create(
            {"name": "µg/g", "category_id": self.category.id, "factor": 0.001}
        )
        self.applicability.write({"unit_id": micrograms.id, "loq": 5})
        self.assertEqual(self.standards()["warnings"], [])
        self.applicability.loq = 20
        self.assertEqual(len(self.standards()["warnings"]), 1)

    def test_no_limit_for_the_sample_type_warns(self):
        self.offer(self.parameter, self.mineral_water)
        mineral = self.new_test()
        mineral.sample_id.write({"sample_type_id": self.mineral_water.id, "regulation_id": self.regulation.id})
        standards = self.standards(mineral)
        self.assertTrue(standards["comparison"])
        self.assertEqual(standards["limit"], "")
        self.assertTrue(any("insufficient basis" in warning for warning in standards["warnings"]))

    def test_regulation_no_longer_in_force_warns(self):
        self.regulation.valid_until = self.env[MODEL_ACCREDITATION_CERTIFICATE]._laboratory_today() - timedelta(days=1)
        self.assertTrue(any("no longer in force" in warning for warning in self.standards()["warnings"]))

    def test_sample_without_a_regulation_shows_no_limit_or_warning(self):
        self.sample.regulation_id = False
        standards = self.standards()
        self.assertFalse(standards["comparison"])
        self.assertEqual(standards["regulation_code"], "")
        self.assertEqual(standards["warnings"], [])

    def test_method_without_steps_says_so(self):
        self.method.step_ids.unlink()
        self.assertFalse(self.method.has_steps)
        self.assertFalse(self.test.method_has_steps)
        self.assertFalse(self.standards()["has_steps"])
        self.assertFalse(self.pair.method_has_steps)

    def test_task_and_booking_show_the_panel(self):
        task = self.testing_task(self.test, self.tester)
        self.assertIn("VILAS 9001", str(task.with_user(self.tester.user_id).standards_html))
        booking = self.schedule(self.test, self.tester)[:1]
        self.assertIn("QCVN 6-1:2010/BYT", str(booking.standards_html))

    def test_mobile_detail_carries_the_standards(self):
        self.assertEqual(self.test._mobile_detail()["standards"]["regulation_code"], "QCVN 6-1:2010/BYT")
