from datetime import timedelta
from typing import cast

from freezegun import freeze_time
from lxml import etree

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_SAMPLE_TYPE,
)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestCertificateKinds(SchedulingCase):
    """The laboratory holds an accreditation for lead on surface water only, so the case's lead test on bottled water is
    outside it. A record of another kind covers bottled water."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.surface_water = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Surface water"})
        cls.offer(cls.parameter, cls.surface_water)
        cls.Certificate = cls.env[MODEL_ACCREDITATION_CERTIFICATE]
        cls.today = cls.Certificate._laboratory_today()
        cls.accreditation = cls.Certificate.create(
            {"code": "VILAS 9001", "scope_line_ids": [cls.scope_line(cls.method, cls.parameter, cls.surface_water)]}
        )

    def record(self, kind, **values):
        return self.Certificate.create(
            {
                "code": f"{kind}-1",
                "kind": kind,
                "scope_line_ids": [self.scope_line(self.method, self.parameter, self.sample_type)],
                **values,
            }
        )

    def key(self, sample_type=None):
        return (self.method.id, self.parameter.id, (sample_type or self.sample_type).id)

    def test_a_new_record_is_an_accreditation(self):
        self.assertEqual(self.accreditation.kind, "accreditation")

    def test_a_testing_registration_covering_the_test_unlocks_it_without_accrediting_it(self):
        self.record("testing_registration")

        self.assertFalse(self.test.accreditation_locked)
        self.assertFalse(self.test.is_accredited)

    def test_an_environmental_monitoring_eligibility_covering_the_test_unlocks_it(self):
        self.record("environmental_monitoring")

        self.assertFalse(self.test.accreditation_locked)

    def test_a_designation_covering_the_test_leaves_it_locked(self):
        self.record("designation")

        self.assertTrue(self.test.accreditation_locked)

    def test_a_designation_alone_locks_nothing(self):
        self.accreditation.unlink()
        self.record("designation", scope_line_ids=[])

        self.assertFalse(self.test.outside_accreditation)

    def test_a_testing_registration_alone_locks_the_tests_outside_it(self):
        self.accreditation.unlink()
        self.record(
            "testing_registration", scope_line_ids=[self.scope_line(self.method, self.parameter, self.surface_water)]
        )

        self.assertTrue(self.test.accreditation_locked)

    def test_changing_the_kind_to_one_that_locks_unlocks_the_tests_it_covers(self):
        designation = self.record("designation")
        self.assertTrue(self.test.accreditation_locked)

        designation.kind = "testing_registration"

        self.assertFalse(self.test.accreditation_locked)

    def test_the_mark_follows_the_scope_line_and_its_sample_type(self):
        self.record("designation", report_mark="(b)")
        ScopeLine = self.env[MODEL_ACCREDITATION_SCOPE_LINE]

        marks = ScopeLine._marks({self.key(), self.key(self.surface_water)}, self.today)

        self.assertEqual(marks, {self.key(): "(b)"})

    def test_an_expired_record_prints_no_mark(self):
        self.record("designation", report_mark="(b)", valid_until=self.today - timedelta(days=1))
        ScopeLine = self.env[MODEL_ACCREDITATION_SCOPE_LINE]

        self.assertEqual(ScopeLine._marks({self.key()}, self.today), {})
        self.assertEqual(ScopeLine._marks({self.key()}, self.today, any_day=True), {self.key(): "(b)"})

    def test_a_line_without_a_sample_type_shows_its_warning(self):
        line = self.accreditation.scope_line_ids
        self.assertFalse(line.confirm_warning)
        self.env.cr.execute(
            "DELETE FROM medilab_accreditation_scope_line_sample_type_rel WHERE line_id = %s", [line.id]
        )
        line.invalidate_recordset()
        line._compute_to_confirm()

        self.assertEqual(line.confirm_warning, "Missing parameter or sample type")

    def test_the_kind_is_shown_on_the_form_and_the_list_and_filters_and_groups_the_search(self):
        views = self.Certificate.get_views([(False, "form"), (False, "list"), (False, "search")])
        for view_type in ("form", "list"):
            with self.subTest(view_type):
                arch = etree.fromstring(views["views"][view_type]["arch"])
                self.assertTrue(arch.xpath("//field[@name='kind']"))
        search = etree.fromstring(views["views"]["search"]["arch"])
        self.assertEqual(
            sorted(cast("list[str]", search.xpath("//filter[contains(@domain, \"'kind'\")]/@name"))),
            ["accreditation", "designation", "environmental_monitoring", "other", "testing_registration"],
        )
        self.assertTrue(search.xpath("//filter[contains(@context, \"'group_by': 'kind'\")]"))
        self.assertEqual(self.Certificate._description, "Accreditation, Registration or Designation")
