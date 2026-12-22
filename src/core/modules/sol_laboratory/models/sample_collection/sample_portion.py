from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_MIXIN,
    MODEL_DEPARTMENT,
    MODEL_PERMISSION_MIXIN,
    MODEL_SAMPLE,
    MODEL_SAMPLE_PORTION,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_SAMPLING_SNAPSHOT_MIXIN,
    MODEL_TEST_PARAMETER,
)

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_portion as SamplePortionBase
else:
    SamplePortionBase = object


# Phần Mẫu
class SamplePortion(models.Model, SamplePortionBase):
    _name = MODEL_SAMPLE_PORTION
    _inherit = [MODEL_SAMPLING_SNAPSHOT_MIXIN, MODEL_PERMISSION_MIXIN, MODEL_AUDIT_MIXIN]
    _description = "Sample Portion"
    _order = "sample_id, number"
    _rec_name = "code"
    _permission_actions = ("read",)

    if not TYPE_CHECKING:
        # The sample the portion is split from.
        sample_id = fields.Many2one(MODEL_SAMPLE, required=True, ondelete="cascade", index=True, readonly=True)
        # The portion's number among the sample's portions, counted from 1.
        number = fields.Integer(required=True, readonly=True)
        # The sample's lab code followed by the portion's number, printed on its label.
        code = fields.Char(required=True, readonly=True)
        # The department that tests the portion.
        department_id = fields.Many2one(MODEL_DEPARTMENT, required=True, ondelete="restrict", readonly=True)
        # The sample tests the portion is for; a test cancelled after the split is left out.
        test_ids = fields.Many2many(
            MODEL_SAMPLE_TEST, string="Tests", readonly=True, domain=[("status", "!=", "cancelled")]
        )
        # The parameters of the tests the portion is for, which name them where the sample is known.
        parameter_ids = fields.Many2many(MODEL_TEST_PARAMETER, string="Parameters", compute="_compute_parameter_ids")

    _code_unique = models.Constraint("UNIQUE(code)", "A sample portion's code must be unique.")

    @api.depends("test_ids.parameter_id", "test_ids.status")
    def _compute_parameter_ids(self):
        for portion in self:
            portion.parameter_ids = portion.test_ids.parameter_id

    @api.model
    def _codes_by_test(self, test_ids):
        """The codes of the portions each of the sample tests uses, by the test's id; a test of a sample that was not
        split has none. Read with full rights: a portion's code tells no more than its sample's lab code."""
        codes = {}
        for portion in self.sudo().search([("test_ids", "in", test_ids)]):
            for test in portion.test_ids:
                codes.setdefault(test.id, []).append(portion.code)
        return {test_id: ", ".join(portion_codes) for test_id, portion_codes in codes.items()}

    @api.model
    def _split_samples(self, sample_ids):
        """Split each sample whose tests need more than one portion, once: one portion for each department that tests
        it and each sampling group its testing methods form there, sized by their sampling requirements as they stand
        now. A test accepted on a subcontracted way goes to the department of the default way, which outsources it, but
        is sized by the method the customer accepted. Cancelled tests and tests without a department are left out."""
        samples = self.env[MODEL_SAMPLE].browse(sample_ids).sudo()
        for sample in samples.filtered(lambda sample: not sample.portion_ids):
            planned = self._plan_portions(sample)
            if len(planned) > 1:
                self._create_portions(sample, planned)

    @api.model
    def _plan_portions(self, sample):
        """The department, sampling group row (None for methods without a sampling requirement), testing methods and
        tests of each portion the sample splits into."""
        department_of, method_of = {}, {}
        for test, way in sample._way_by_test().items():
            if way.department_id and test.status != "cancelled":
                department_of[test] = way.department_id
                method_of[test] = test.accepted_method_id.method_id or way.method_id
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].sudo()
        planned = []
        for department in sorted(set(department_of.values()), key=lambda dept: dept.name or ""):
            tests = sample.test_ids.filtered(lambda test, department=department: department_of.get(test) == department)
            rows, missing = requirements._sampling_rows(
                sample.sample_type_id, tests.mapped(lambda test: method_of[test])
            )
            groups = [(row, row["methods"]) for row in rows] + ([(None, missing)] if missing else [])
            planned += [
                (department, row, methods, tests.filtered(lambda test, methods=methods: method_of[test] in methods))
                for row, methods in groups
            ]
        return planned

    @api.model
    def _create_portions(self, sample, planned):
        """Create the planned portions of the sample, numbered in order."""
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].sudo()
        # ponytail: a sampling group whose methods state amounts in two units gives a portion per unit.
        for number, (department, row, methods, tests) in enumerate(planned, start=1):
            requirement = row["requirements"][:1] if row else requirements
            portion = self.sudo().create(
                {
                    "sample_id": sample.id,
                    "number": number,
                    "code": f"{sample.code}-{number}",
                    "department_id": department.id,
                    "group_number": row["group"] if row else 0,
                    "container_type": requirement.container_type,
                    "preservation": requirement.preservation,
                    "amount": row["amount"] if row else 0,
                    "unit_id": row["unit"].id if row else False,
                    "method_ids": methods.ids,
                    "test_ids": tests.ids,
                }
            )
            portion._copy_translations(requirement)
