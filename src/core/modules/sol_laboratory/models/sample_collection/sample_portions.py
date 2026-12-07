from typing import TYPE_CHECKING

from odoo import api, fields, models

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE,
    MODEL_SAMPLE_PORTION,
    MODEL_SAMPLING_REQUIREMENT,
)
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_PORTION_READER_GROUPS

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample as SamplePortionsBase
else:
    SamplePortionsBase = object


# Mẫu: the portions the laboratory splits the sample into for the departments that test it.
class SamplePortions(models.Model, SamplePortionsBase):
    _inherit = MODEL_SAMPLE

    if not TYPE_CHECKING:
        # Portions the laboratory split the sample into; empty for a sample tested whole.
        portion_ids = fields.One2many(
            MODEL_SAMPLE_PORTION, "sample_id", string="Portions", groups=SAMPLE_PORTION_READER_GROUPS
        )

    def _split_portions(self):
        """Split each sample whose tests need more than one portion, once: one portion for each department that tests
        it and each sampling group its testing methods form there, sized by their sampling requirements. Cancelled
        tests and tests without a department are left out."""
        requirements = self.env[MODEL_SAMPLING_REQUIREMENT].sudo()
        portions = self.env[MODEL_SAMPLE_PORTION].sudo()
        for sample in self.sudo().filtered(lambda sample: not sample.portion_ids):
            ways = {
                test: way
                for test, way in sample._way_by_test().items()
                if way.department_id and test.status != "cancelled"
            }
            planned = []
            for department in sorted({way.department_id for way in ways.values()}, key=lambda dept: dept.name or ""):
                tests = sample.test_ids.filtered(
                    lambda test, department=department: test in ways and ways[test].department_id == department
                )
                methods = tests.mapped(lambda test: ways[test].method_id)
                rows, missing = requirements._sampling_rows(sample.sample_type_id, methods)
                for row in rows:
                    planned.append(
                        (department, row, tests.filtered(lambda test, row=row: ways[test].method_id in row["methods"]))
                    )
                if missing:
                    planned.append(
                        (
                            department,
                            None,
                            tests.filtered(lambda test, missing=missing: ways[test].method_id in missing),
                        )
                    )
            if len(planned) < 2:
                continue
            # ponytail: a sampling group whose methods state amounts in two units gives a portion per unit.
            for number, (department, row, tests) in enumerate(planned, start=1):
                requirement = row["requirements"][:1] if row else requirements
                portion = portions.create(
                    {
                        "sample_id": sample.id,
                        "code": f"{sample.code}-{number}",
                        "department_id": department.id,
                        "group_number": row["group"] if row else 0,
                        "container_type": requirement.container_type,
                        "preservation": requirement.preservation,
                        "amount": row["amount"] if row else 0,
                        "unit_id": row["unit"].id if row else False,
                        "method_ids": (row["methods"] if row else tests.mapped(lambda test: ways[test].method_id)).ids,
                        "test_ids": tests.ids,
                    }
                )
                portion._copy_translations(requirement)

    @api.model
    def _search_by_label(self, code):
        """The sample of a scanned lab code or portion code, as the person may read it, and the portion scanned."""
        code = (code or "").strip()
        portion = self.env[MODEL_SAMPLE_PORTION].sudo().search([("code", "=", code)], limit=1)
        domain = [("id", "=", portion.sample_id.id)] if portion else [("code", "=", code)]
        return self.search(domain, limit=1), portion
