from odoo.tests import tagged

from .common import MasterDataCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_SAMPLE_TYPE,
    MODEL_TESTING_METHOD,
)


@tagged("post_install", "-at_install")
class TestAccreditationScopeSummary(MasterDataCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.method_two = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "SCOPE-SUMMARY-M2", "name": "Second method", "field_id": cls.testing_field.id}
        )
        cls.parameter_two = cls.create_parameter("Cadmium (Cd)", cls.group)
        cls.parameter_three = cls.create_parameter("Arsenic (As)", cls.group)
        cls.water = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Summary water"})
        cls.food = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Summary food"})
        cls.certificate = cls.env[MODEL_ACCREDITATION_CERTIFICATE].create(
            {
                "code": "VILAS-SUMMARY",
                "scope_line_ids": [
                    cls.scope_line(cls.method, cls.parameter | cls.parameter_two, cls.water),
                    cls.scope_line(cls.method, cls.parameter_three, cls.water),
                    cls.scope_line(cls.method_two, cls.parameter, cls.food),
                ],
            }
        )

    def counts(self):
        certificate = self.certificate
        return (
            certificate.scope_line_count,
            certificate.scope_method_count,
            certificate.scope_parameter_count,
            certificate.scope_sample_type_count,
        )

    def test_summary_counts_distinct_records(self):
        self.assertEqual(self.counts(), (3, 2, 3, 2))

    def test_summary_follows_the_lines(self):
        self.certificate.scope_line_ids[0].parameter_ids = self.parameter
        self.assertEqual(self.counts(), (3, 2, 2, 2))
        self.certificate.scope_line_ids[2].unlink()
        self.assertEqual(self.counts(), (2, 1, 2, 1))
        self.certificate.scope_line_ids.unlink()
        self.assertEqual(self.counts(), (0, 0, 0, 0))
