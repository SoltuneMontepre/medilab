from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, sign_shown
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_LABEL,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLING_REQUIREMENT,
    MODEL_SUBCONTRACTOR,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_LABEL_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

SCANNER_PERMISSIONS = ("sample_read_all", "sample_handover_read_own_department", "sample_handover_edit_own_department")
# What sample delivery staff may do in the central store, as the demo staff may.
STAFF_PERMISSIONS = ("sample_read_all", "sample_handover_read_all", "sample_handover_create_all")


@tagged("post_install", "-at_install")
class TestSamplePortions(RequestCase):
    """One bottle of water collected for lead, tested by the case's department, and coliforms, tested by
    microbiology: the laboratory splits it into a portion for each when its label is printed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.microbiology = cls.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        cls.coliform_method = cls.env[MODEL_TESTING_METHOD].create(
            {"code": "TEST-PORTION-MPN", "name": "Coliforms by MPN", "field_id": cls.testing_field.id}
        )
        cls.coliforms = cls.create_parameter("Coliforms", cls.group)
        cls.coliform_way = cls.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": cls.coliforms.id,
                "method_id": cls.coliform_method.id,
                "department_id": cls.microbiology.id,
            }
        )
        cls.offer(cls.coliforms, cls.sample_type, cls.coliform_way)
        cls.coliform_test = cls.env[MODEL_SAMPLE_TEST].create(
            {"sample_id": cls.sample.id, "parameter_id": cls.coliforms.id}
        )
        cls.lead_test = cls.sample.test_ids - cls.coliform_test
        cls.require(cls.method, 500, "Polyethylene bottle", "Acidified with HNO3")
        cls.coliform_requirement = cls.require(cls.coliform_method, 250, "Sterile glass bottle", "Cooled to 4 °C")

    @classmethod
    def require(cls, method, amount, container, preservation):
        return cls.require_sampling(
            method,
            cls.sample_type,
            amount=amount,
            unit_id=cls.unit.id,
            container_type=container,
            preservation=preservation,
        )

    def scanner(self, login, department, permissions=SCANNER_PERMISSIONS):
        return self.env[MODEL_PERSON].create(
            {
                "name": login,
                "login": login,
                "department_id": department.id if department else False,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(self.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
                            for code in permissions
                        ]
                    )
                ],
            }
        )

    def staff_handovers(self):
        return self.env[MODEL_SAMPLE_HANDOVER].with_user(self.scanner("tai.portion", None, STAFF_PERMISSIONS).user_id)

    def add_test(self, name, code, department):
        """Add a test of a new parameter, tested in the department by a new method, and return the test and the
        method."""
        method = self.env[MODEL_TESTING_METHOD].create(
            {"code": code, "name": f"{name} by {code}", "field_id": self.testing_field.id}
        )
        parameter = self.create_parameter(name, self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": parameter.id, "method_id": method.id, "department_id": department.id}
        )
        self.offer(parameter, self.sample_type, way)
        return self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": parameter.id}), method

    def add_arsenic(self):
        """Add arsenic, tested in the case's department by a method without a sampling requirement, which gives the
        department a second portion."""
        _test, method = self.add_test("Arsenic", "TEST-PORTION-AS", self.department)
        self.env[MODEL_SAMPLING_REQUIREMENT].search([("method_id", "=", method.id)]).unlink()

    def receive(self):
        """Have the customer sign for the sample and receive it as one bottle."""
        sign_shown(self.handover_for(self.sample), SIGNATURE_PNG)
        self.sample.with_user(self.env.ref("sol_laboratory.person_administrator").user_id).action_receive(
            1, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )

    def render_label(self):
        html, _kind = self.env["ir.actions.report"]._render_qweb_html(SAMPLE_LABEL_REPORT, self.sample.ids)
        return html.decode()

    def print_label(self):
        """Receive the sample and print its labels."""
        self.receive()
        return self.render_label()

    def by_department(self):
        """The sample's portions of the case's department and of microbiology."""
        return self.sample.portion_ids.sorted(lambda portion: portion.department_id != self.department)

    def test_printing_the_label_splits_the_sample_into_a_portion_per_department_sized_by_its_method(self):
        html = self.print_label()

        portions = self.sample.portion_ids
        self.assertEqual(portions.mapped("code"), [f"{self.sample.code}-1", f"{self.sample.code}-2"])
        lead, coliforms = portions.sorted(lambda portion: portion.department_id != self.department)
        self.assertEqual(
            (lead.department_id, lead.test_ids, lead.amount, lead.container_type),
            (self.department, self.lead_test, 500, "Polyethylene bottle"),
        )
        self.assertEqual(
            (coliforms.department_id, coliforms.test_ids, coliforms.amount, coliforms.preservation),
            (self.microbiology, self.coliform_test, 250, "Cooled to 4 °C"),
        )
        self.assertEqual(lead.parameter_ids, self.lead_test.parameter_id)
        for portion in portions:
            self.assertIn(portion.code, html)
        self.assertIn("Microbiology", html)

        self.env["ir.actions.report"]._render_qweb_html(SAMPLE_LABEL_REPORT, self.sample.ids)
        self.assertEqual(self.sample.portion_ids, portions)

    def test_a_long_department_is_shortened_on_the_two_lines_of_its_portions_label(self):
        self.microbiology.name = "Pesticide residues and heavy metals analysis laboratory"
        labels = self.env[MODEL_SAMPLE_LABEL]

        html = self.print_label()

        self.assertIn("Pesticide residues</div>", html)
        self.assertIn("and heavy metals…</div>", html)
        self.assertNotIn("analysis laboratory", html)
        self.assertEqual(labels._department_lines("Microbiology"), ["Microbiology"])
        self.assertEqual(
            labels._department_lines("Dư lượng thuốc bảo vệ thực vật"), ["Dư lượng thuốc bảo", "vệ thực vật"]
        )
        self.assertEqual(
            labels._department_lines("Phòng phân tích dư lượng thuốc bảo vệ thực vật và kim loại nặng trong thực phẩm"),
            ["Phòng phân tích dư", "lượng thuốc bảo…"],
        )
        self.assertEqual(
            labels._department_lines("QUALITY CONTROL AND MICROBIOLOGY WORKS"), ["QUALITY CONTROL", "AND…"]
        )

    def test_a_method_without_a_sampling_requirement_gives_a_portion_without_an_amount(self):
        self.coliform_requirement.unlink()

        self.print_label()

        coliforms = self.sample.portion_ids.filtered(lambda portion: portion.department_id == self.microbiology)
        self.assertEqual((coliforms.group_number, coliforms.amount, coliforms.unit_id), (0, 0, self.unit.browse()))
        self.assertEqual(coliforms.method_ids, self.coliform_method)

    def test_a_sample_whose_tests_share_one_portion_is_not_split(self):
        self.coliform_test._cancel()

        html = self.print_label()

        self.assertFalse(self.sample.portion_ids)
        self.assertNotIn(f"{self.sample.code}-1", html)

    def test_a_department_receives_by_scanning_its_own_portion_not_another_departments(self):
        self.print_label()
        handovers = self.env[MODEL_SAMPLE_HANDOVER]
        handovers.hand_over(self.sample.ids, self.department.id)
        handovers.hand_over(self.sample.ids, self.microbiology.id)
        chemist = self.scanner("an.portion", self.department)
        lead, coliforms = self.sample.portion_ids.sorted(lambda portion: portion.department_id != self.department)

        with self.assertRaisesRegex(UserError, "is the portion of Microbiology"):
            handovers.with_user(chemist.user_id).receive_by_label(coliforms.code)
        received = handovers.with_user(chemist.user_id).receive_by_label(lead.code)

        self.assertEqual((received.department_id, received.status), (self.department, "received"))
        self.assertEqual(self.sample.status, "in_department")
        self.assertEqual(self.sample.with_user(chemist.user_id)._from_label(coliforms.code), (self.sample, coliforms))

    def test_scanning_two_portions_of_one_department_hands_the_sample_over_to_it_once(self):
        self.add_arsenic()
        self.print_label()
        lead, arsenic, coliforms = self.sample.portion_ids

        handed = self.staff_handovers().hand_over_by_labels([lead.code, arsenic.code], self.department.id)

        self.assertEqual((lead.department_id, arsenic.department_id), (self.department, self.department))
        self.assertEqual(coliforms.department_id, self.microbiology)
        self.assertEqual((handed.sample_id, handed.department_id), (self.sample, self.department))
        self.assertEqual(self.sample.handover_ids, handed)

    def test_handing_a_portion_over_to_another_department_hands_nothing_over(self):
        self.print_label()
        coliforms = self.sample.portion_ids.filtered(lambda portion: portion.department_id == self.microbiology)
        handovers = self.staff_handovers()

        with self.assertRaisesRegex(UserError, f"{coliforms.code} is the portion of Microbiology"):
            handovers.hand_over_by_labels([self.sample.code, coliforms.code], self.department.id)
        with self.assertRaisesRegex(UserError, "No sample has the lab code"):
            handovers.hand_over_by_labels([coliforms.code, "PTN.00.00.0000-9"], self.microbiology.id)

        self.assertFalse(self.sample.handover_ids)
        handed = handovers.hand_over_by_labels([self.sample.code, coliforms.code], self.microbiology.id)
        self.assertEqual(handed.department_id, self.microbiology)

    def test_reprinting_the_label_of_a_sample_labelled_before_portions_splits_nothing(self):
        self.receive()
        self.sample.label_printed_at = "2026-11-30 08:00:00"

        html = self.render_label()

        self.assertFalse(self.sample.portion_ids)
        self.assertNotIn(f"{self.sample.code}-1", html)

    def test_reprinting_the_label_after_another_department_is_given_a_test_splits_nothing(self):
        self.coliform_test._cancel()
        self.print_label()
        self.assertFalse(self.sample.portion_ids)

        self.add_test("Yeasts and moulds", "TEST-PORTION-YM", self.microbiology)
        self.render_label()

        self.assertEqual(self.sample._test_departments(), self.department | self.microbiology)
        self.assertFalse(self.sample.portion_ids)

    def test_a_test_accepted_on_a_subcontracted_way_is_sized_by_the_accepted_method(self):
        filtration = self.env[MODEL_TESTING_METHOD].create(
            {"code": "TEST-PORTION-MF", "name": "Coliforms by membrane filtration", "field_id": self.testing_field.id}
        )
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create({"name": "Northern Testing Laboratory"})
        subcontracted = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.coliforms.id, "method_id": filtration.id, "subcontractor_id": subcontractor.id}
        )
        self.offer(self.coliforms, self.sample_type, subcontracted)
        self.require(filtration, 100, "Sterile bag", "Cooled to 4 °C")
        self.coliform_test._cancel()
        outsourced = self.env[MODEL_SAMPLE_TEST].create(
            {
                "sample_id": self.sample.id,
                "parameter_id": self.coliforms.id,
                "parameter_method_id": subcontracted.id,
                "accepted_method_id": subcontracted.id,
            }
        )

        self.print_label()

        _lead, coliforms = self.by_department()
        self.assertEqual(
            (coliforms.department_id, coliforms.test_ids, coliforms.method_ids),
            (self.microbiology, outsourced, filtration),
        )
        self.assertEqual((coliforms.amount, coliforms.container_type), (100, "Sterile bag"))

    def test_two_tests_of_one_department_sharing_a_sampling_group_share_one_portion(self):
        cadmium, method = self.add_test("Cadmium", "TEST-PORTION-CD", self.department)
        self.require(method, 250, "Polyethylene bottle", "Acidified with HNO3")

        self.print_label()

        lead, coliforms = self.by_department()
        self.assertEqual((lead.test_ids, lead.amount), (self.lead_test | cadmium, 750))
        self.assertEqual(coliforms.test_ids, self.coliform_test)

    def test_a_department_whose_tests_share_one_sampling_group_is_not_split_alone(self):
        _cadmium, method = self.add_test("Cadmium", "TEST-PORTION-CD", self.department)
        self.require(method, 250, "Polyethylene bottle", "Acidified with HNO3")
        self.coliform_test._cancel()

        self.print_label()

        self.assertFalse(self.sample.portion_ids)

    def test_a_test_cancelled_after_the_split_no_longer_shows_on_its_portion(self):
        self.print_label()
        _lead, coliforms = self.by_department()

        self.coliform_test._cancel()

        self.assertFalse(coliforms.test_ids)
        self.assertFalse(coliforms.parameter_ids)
        self.assertEqual(assert_instance(self.sample._mobile_portion(coliforms), dict)["tests"], [])

    def test_a_head_of_department_reads_only_their_departments_portions(self):
        self.print_label()
        _lead, coliforms = self.by_department()
        head = self.scanner("hoa.portion", self.microbiology, ("sample_read_all", "sample_portion_read_own_department"))
        tester = self.scanner("binh.portion", self.microbiology, ("sample_read_all",))

        self.assertEqual(self.sample.with_user(head.user_id).portion_ids, coliforms)
        with self.assertRaises(AccessError):
            self.sample.with_user(tester.user_id).read(["portion_ids"])

    def test_each_department_receives_a_split_sample_by_the_samples_own_label(self):
        self.print_label()
        handovers = self.env[MODEL_SAMPLE_HANDOVER]
        handovers.hand_over(self.sample.ids, self.department.id)
        handovers.hand_over(self.sample.ids, self.microbiology.id)

        for department, login in ((self.department, "an.portion"), (self.microbiology, "chi.portion")):
            person = self.scanner(login, department)
            received = handovers.with_user(person.user_id).receive_by_label(self.sample.code)
            self.assertEqual((received.department_id, received.status), (department, "received"))
