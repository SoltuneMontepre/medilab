from datetime import date, timedelta

from freezegun import freeze_time

from odoo.exceptions import UserError
from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_MACHINE_BOOKING,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TEST_UNLOCK,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACTOR,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.services.type_values import value_as


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestAccreditationLock(SchedulingCase):
    """The laboratory is accredited for lead on surface water only, so the case's lead test on bottled water is outside
    its scope."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.surface_water = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water"})
        cls.offer(cls.parameter, cls.surface_water)
        Certificate = cls.env[MODEL_ACCREDITATION_CERTIFICATE]
        today = Certificate._laboratory_today()
        cls.certificate = Certificate.create(
            {
                "code": "VILAS 9001",
                "valid_from": today - timedelta(days=10),
                "valid_until": today + timedelta(days=10),
                "scope_line_ids": [cls.scope_line(cls.method, cls.parameter, cls.surface_water)],
            }
        )
        cls.lab_head = cls.create_person(
            "Nguyen Thi Giang",
            cls.department,
            "giang.nguyen",
            permissions=("sample_test.read.all", "machine_booking.read.all", "machine_booking.edit.all"),
        )

    def plan(self):
        self.env[MODEL_MACHINE_BOOKING]._plan(self.department)

    def cover_bottled_water(self):
        self.certificate.scope_line_ids = [self.scope_line(self.method, self.parameter, self.sample_type)]

    def test_test_outside_the_scope_is_locked(self):
        self.testing_task(self.test, self.tester)
        self.assertTrue(self.test.outside_accreditation)
        self.assertTrue(self.test.accreditation_locked)
        self.assertIn("outside the accreditation scope", self.test._booking_refusal())

    def test_test_inside_the_scope_is_not_locked(self):
        self.cover_bottled_water()
        self.testing_task(self.test, self.tester)
        self.assertFalse(self.test.accreditation_locked)
        self.assertEqual(self.test._booking_refusal(), "")

    def test_the_plan_chooses_only_ways_inside_the_scope(self):
        icp = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": self.parameter.id,
                "method_id": self.env[MODEL_TESTING_METHOD]
                .create({"code": "SMEWW 3120:2023", "name": "Metals by ICP-OES", "field_id": self.testing_field.id})
                .id,
                "department_id": self.department.id,
            }
        )
        self.offer(self.parameter, self.sample_type, icp)
        self.certificate.scope_line_ids = [self.scope_line(icp.method_id, self.parameter, self.sample_type)]
        Booking = self.env[MODEL_MACHINE_BOOKING]

        self.assertEqual(Booking._slot_ways(self.test, self.department), icp)

        self.test.with_user(self.lab_head.user_id).action_unlock_accreditation("Customer asked for AAS.")
        self.assertEqual(Booking._slot_ways(self.test, self.department), self.pair | icp)

    def test_locked_test_is_not_planned(self):
        self.testing_task(self.test, self.tester)
        self.plan()
        self.assertFalse(self.test.booking_ids.filtered(lambda booking: booking.status != "cancelled"))

    def test_locked_test_takes_no_result(self):
        self.testing_task(self.test, self.tester)
        test = self.test.with_user(self.tester.user_id)
        self.assertIn("outside the accreditation scope", test._result_refusal())
        self.assertFalse(test.can_enter_result)

    def test_nothing_is_locked_before_the_laboratory_records_a_certificate(self):
        self.certificate.unlink()
        self.assertFalse(self.test.outside_accreditation)
        self.assertFalse(self.test.accreditation_locked)

    def test_first_certificate_locks_the_tests_it_does_not_cover(self):
        self.certificate.unlink()
        self.env[MODEL_ACCREDITATION_CERTIFICATE].create(
            {"code": "VILAS 9002", "scope_line_ids": [self.scope_line(self.method, self.parameter, self.surface_water)]}
        )
        self.assertTrue(self.test.accreditation_locked)

    def test_lab_head_unlocks_with_a_reason(self):
        self.testing_task(self.test, self.tester)
        self.test.with_user(self.lab_head.user_id).action_unlock_accreditation("Customer asked for it in writing.")
        self.assertFalse(self.test.accreditation_locked)
        self.assertTrue(self.test.outside_accreditation)
        self.assertEqual(self.test.accreditation_unlocked_by_id, self.lab_head)
        self.assertEqual(self.test.accreditation_unlock_reason, "Customer asked for it in writing.")
        self.assertTrue(self.test.booking_ids.filtered(lambda booking: booking.status in ("proposed", "scheduled")))
        self.assertFalse(self.test.is_accredited)

    def test_unlock_needs_a_reason(self):
        with self.assertRaises(UserError):
            self.test.with_user(self.lab_head.user_id).action_unlock_accreditation("  ")
        self.assertTrue(self.test.accreditation_locked)

    def test_head_of_department_cannot_unlock(self):
        with self.assertRaises(UserError):
            self.test.with_user(self.head.user_id).action_unlock_accreditation("Urgent")
        with self.assertRaises(UserError):
            self.test.with_user(self.head.user_id).write({"accreditation_unlock_reason": "Urgent"})

    def test_administrator_unlocks_like_the_lab_head(self):
        administrator = self.create_person(
            "Pham Van Hung", login="hung.pham", roles=self.env.ref("sol_laboratory.role_administrator")
        )
        self.testing_task(self.test, self.tester)
        test = self.test.with_user(administrator.user_id)
        self.assertTrue(test.can_unlock_accreditation)
        # The Unlock button and the list's action show to this group.
        self.assertTrue(administrator.user_id.has_group("sol_laboratory.group_permission_machine_booking_edit_all"))
        wizard = (
            self.env[MODEL_SAMPLE_TEST_UNLOCK]
            .with_user(administrator.user_id)
            .with_context(active_model=self.test._name, active_ids=self.test.ids)
            .create({"reason": "Customer asked for it in writing."})
        )
        wizard.action_unlock()
        self.assertFalse(self.test.accreditation_locked)
        self.assertEqual(self.test.accreditation_unlocked_by_id, administrator)

    def test_unlock_from_the_list(self):
        other = self.new_test()
        wizard = (
            self.env[MODEL_SAMPLE_TEST_UNLOCK]
            .with_user(self.lab_head.user_id)
            .with_context(active_model=self.test._name, active_ids=(self.test | other).ids)
            .create({"reason": "Research work agreed with the customer."})
        )
        self.assertEqual(wizard.sample_test_ids, self.test | other)
        wizard.action_unlock()
        self.assertFalse((self.test | other).filtered("accreditation_locked"))

    def test_expired_certificate_locks_and_returns_the_booking(self):
        self.cover_bottled_water()
        self.testing_task(self.test, self.tester)
        booking = self.schedule(self.test, self.tester).filtered(lambda line: line.status == "scheduled")
        self.assertTrue(booking)
        self.certificate.action_archive()
        self.assertTrue(self.test.accreditation_locked)
        self.assertNotEqual(booking.status, "scheduled")
        self.assertFalse(self.test.booking_ids.filtered(lambda line: line.status in ("proposed", "scheduled")))

    def test_unlocked_test_stays_unlocked_when_a_certificate_changes(self):
        self.test.with_user(self.lab_head.user_id).action_unlock_accreditation("Customer asked for it.")
        self.certificate.valid_until = value_as(self.certificate.valid_until, date) + timedelta(days=30)
        self.assertFalse(self.test.accreditation_locked)

    def test_subcontracted_test_is_never_locked(self):
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": self.parameter.id,
                "method_id": self.method.id,
                "subcontractor_id": self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Lab"}).id,
            }
        )
        self.offer(self.parameter, self.sample_type, way)
        self.test.parameter_method_id = way
        self.assertFalse(self.test.accreditation_locked)
        self.assertFalse(self.test.outside_accreditation)

    def test_finished_test_keeps_its_value(self):
        self.test.sudo().write({"status": "cancelled"})
        self.cover_bottled_water()
        self.assertTrue(self.test.outside_accreditation)
        self.assertFalse(self.test.accreditation_locked)
