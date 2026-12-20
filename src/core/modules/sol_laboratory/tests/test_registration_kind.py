from typing import cast

from lxml import etree

from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_QUALITY_REGISTRATION


@tagged("post_install", "-at_install")
class TestRegistrationKind(TransactionCase):
    """A registration or designation says what kind of record it is."""

    def test_a_new_record_is_of_the_other_kind(self):
        registration = self.env[MODEL_QUALITY_REGISTRATION].create({"name": "Food testing registration"})

        self.assertEqual(registration.kind, "other")

    def test_the_kind_is_shown_on_the_form_and_the_list_and_filters_and_groups_the_search(self):
        views = self.env[MODEL_QUALITY_REGISTRATION].get_views([(False, "form"), (False, "list"), (False, "search")])
        for view_type in ("form", "list"):
            with self.subTest(view_type):
                arch = etree.fromstring(views["views"][view_type]["arch"])
                self.assertTrue(arch.xpath("//field[@name='kind']"))
        search = etree.fromstring(views["views"]["search"]["arch"])
        self.assertEqual(
            sorted(cast("list[str]", search.xpath("//filter[contains(@domain, \"'kind'\")]/@name"))),
            ["designation", "environmental_monitoring", "other", "testing_registration"],
        )
        self.assertTrue(search.xpath("//filter[contains(@context, \"'group_by': 'kind'\")]"))
        self.assertEqual(self.env[MODEL_QUALITY_REGISTRATION]._description, "Registration or Designation")
