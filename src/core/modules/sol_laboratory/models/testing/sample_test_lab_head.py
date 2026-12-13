from typing import TYPE_CHECKING

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_SAMPLE_TEST

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_sample_test as SampleTestLabHeadBase
else:
    SampleTestLabHeadBase = object

# Bookings that have not started, which a change of way of testing returns to the plan.
NOT_STARTED_BOOKING_STATUSES = ("proposed", "scheduled")


# Chỉ Tiêu Của Mẫu: what the Lab Head changes on a sample test in any department.
class SampleTestLabHead(models.Model, SampleTestLabHeadBase):
    _inherit = MODEL_SAMPLE_TEST

    if not TYPE_CHECKING:
        # True when the current user decides as the Lab Head.
        is_lab_head = fields.Boolean(compute="_compute_is_lab_head")
        # True when the sample's type, regulation and tests were agreed on the customer's order.
        agreed_on_order = fields.Boolean(related="sample_id.agreed_on_order")

    @api.depends_context("uid")
    def _compute_is_lab_head(self):
        lab_head = self.env[MODEL_MACHINE_BOOKING]._is_lab_head()
        for test in self:
            test.is_lab_head = lab_head

    def write(self, vals):
        if "parameter_method_id" not in vals or self.env.su:
            return super().write(vals)
        changed = self.filtered(lambda test: test.parameter_method_id.id != vals["parameter_method_id"])
        result = super().write(vals)
        changed._check_way_keeps_department()
        changed._replan_for_new_way()
        return result

    def _check_way_keeps_department(self):
        """A testing task stays in the department of its way of testing, so a new way is one of that department."""
        for test in self:
            department = test._testing_task().department_id
            if department and test.parameter_method_id.department_id != department:
                raise UserError(
                    self.env._(
                        "%(test)s is tested in %(department)s; choose a way of testing of that department.",
                        test=test.display_name,
                        department=department.name,
                    )
                )

    def _replan_for_new_way(self):
        """Bookings not started for another method go back to the plan, which books the new way."""
        bookings = self.sudo().booking_ids.filtered(
            lambda booking: (
                booking.status in NOT_STARTED_BOOKING_STATUSES
                and booking.method_id != booking.sample_test_id.parameter_method_id.method_id
            )
        )
        if bookings:
            bookings._set({"status": "cancelled"})
            bookings._plan(bookings.department_id)
