from datetime import datetime
from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_ACCREDITATION_CERTIFICATE,
    MODEL_ACCREDITATION_SCOPE_LINE,
    MODEL_DEPARTMENT,
    MODEL_MEASUREMENT_UNIT,
    MODEL_PARAMETER_GROUP,
    MODEL_PARAMETER_METHOD,
    MODEL_PARAMETER_METHOD_SAMPLE_TYPE,
    MODEL_SAMPLE_TYPE,
    MODEL_SUBCONTRACTOR,
    MODEL_TEST_PARAMETER,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
    MODEL_UNIT_CATEGORY,
)
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_ACCEPT,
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
    SUGGESTED_RULES,
)
from odoo.addons.sol_onboarding.services.adapters.base import Fetched, StagedValues
from odoo.addons.sol_onboarding.services.scope_limit import unit_key
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase

CERTIFICATE_CODE = "VILAS 9821"
MATERIAL = "Aviation turbine fuel, aviation gasoline"
MATERIAL_VI = "Nhiên liệu tuốc bin hàng không, xăng hàng không"
# A row of the list: its method code, test name and suggested parameters in English and Vietnamese. The last row's
# parameter is rejected, so its line is incomplete.
ROWS = (
    ("ZZ 9821-1", "Determination of freezing point", (("Freezing point", "Nhiệt độ kết tinh"),)),
    ("ZZ 9821-2", "Determination of density", (("Density", "Khối lượng riêng"),)),
    ("ZZ 9821-3", "Determination of kinematic viscosity", (("Kinematic viscosity", "Độ nhớt động học"),)),
    ("ZZ 9821-4", "Determination of appearance", (("Appearance", "Ngoại quan"),)),
)
REJECTED_KEY = "appearance"


@tagged("post_install", "-at_install")
class TestAcceptingScopeLines(OnboardingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.field = cls.env[MODEL_TESTING_FIELD].create({"code": "ZZSCOPEFLD", "name": "Scope line field"})
        cls.group = cls.env[MODEL_PARAMETER_GROUP].create({"name": "Scope line group"})
        cls.department = cls.env[MODEL_DEPARTMENT].create({"name": "Scope line department"})
        category = cls.env[MODEL_UNIT_CATEGORY].create({"name": "Scope line category"})
        cls.unit = cls.env[MODEL_MEASUREMENT_UNIT].create({"name": "zz-line-unit", "category_id": category.id})
        cls.percent = cls.env[MODEL_MEASUREMENT_UNIT].create({"name": "zz-percent", "category_id": category.id})
        cls.mg_kg = cls.env[MODEL_MEASUREMENT_UNIT].create({"name": "MG/KG", "category_id": category.id})

    def setUp(self):
        super().setUp()
        self.collection_run = self.env[MODEL_ONBOARDING_RUN].create({"requested_by_id": self.admin.id})

    def stage(self, rows=ROWS, limit="", ready=True, **certificate_values):
        """Stage the rows as a BoA list does: the certificate, a method per row, the material's sample type, the
        suggested parameters and a scope line per row with the limit. A ready line has a department and a unit. Returns
        the staged certificate and its scope lines."""
        parent = (KIND_CERTIFICATE, CERTIFICATE_CODE)
        material_key = MATERIAL.lower()
        certificate_values = {"code": CERTIFICATE_CODE, "issuing_body": "BoA", **certificate_values}
        items = [
            StagedValues(KIND_CERTIFICATE, CERTIFICATE_CODE, certificate_values, "en_US"),
            StagedValues(KIND_SAMPLE_TYPE, material_key, {"name": MATERIAL, "name_vi": MATERIAL_VI}, "en_US"),
        ]
        lines = []
        for code, test_name, parameters in rows:
            method_key = f"{CERTIFICATE_CODE}: {code}"
            values = {"code": code, "name": test_name, "field_key": ""}
            items.append(StagedValues(KIND_TESTING_METHOD, method_key, values, "en_US", parent=parent))
            for name, name_vi in parameters:
                values = {"name": name, "name_vi": name_vi}
                items.append(
                    StagedValues(KIND_TEST_PARAMETER, name.lower(), values, "en_US", suggested_by=SUGGESTED_RULES)
                )
            values = {
                "method_key": method_key,
                "sample_type_key": material_key,
                "test_vi": "",
                "test_name": test_name,
                "limit": limit,
            }
            lines.append(
                StagedValues(
                    KIND_SCOPE_LINE,
                    f"{method_key}: {MATERIAL}: {test_name}",
                    values,
                    "en_US",
                    parent=parent,
                    links=tuple((KIND_TEST_PARAMETER, name.lower()) for name, _name_vi in parameters),
                    suggested_by=SUGGESTED_RULES,
                )
            )
        fetched = Fetched("https://lab.example/a", "html", b"<p>A</p>", datetime(2026, 10, 21, 8, 0, 0))
        snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(self.collection_run, self.source, fetched)
        staged = self.env[MODEL_ONBOARDING_STAGED_RECORD]._stage(snapshot, [*items, *lines])
        # As the AI leaves a rules suggestion it replaced.
        staged.filtered(lambda record: record.external_key == REJECTED_KEY).state = "rejected"
        lines = staged.filtered(lambda record: record.kind == KIND_SCOPE_LINE)
        if ready:
            lines.write({"department_id": self.department.id, "unit_id": self.unit.id})
        return staged.filtered(lambda record: record.kind == KIND_CERTIFICATE), lines

    def wizard(self, action, **values):
        return self.env[MODEL_ONBOARDING_ACCEPT].with_user(self.admin).with_context(**action["context"]).create(values)

    def run_records(self):
        return self.env[MODEL_ONBOARDING_STAGED_RECORD].search(
            [("run_id", "=", self.collection_run.id), ("state", "=", "to_review")]
        )

    def lab_parameter(self, name):
        return self.env[MODEL_TEST_PARAMETER].create(
            {"name": name, "main_group_id": self.group.id, "group_ids": [self.group.id]}
        )

    def laboratory_needs(self):
        """The Laboratory parameter, method and sample type of the first row."""
        method = self.env[MODEL_TESTING_METHOD].create(
            {"code": "ZZ 9821-1", "name": "Determination of freezing point", "field_id": self.field.id}
        )
        sample_type = self.env[MODEL_SAMPLE_TYPE].create({"name": MATERIAL})
        return self.lab_parameter("Freezing point"), method, sample_type

    def ways(self, parameter):
        return self.env[MODEL_PARAMETER_METHOD].search([("parameter_id", "=", parameter.id)])

    def applicabilities(self, parameter):
        return self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].search([("parameter_id", "=", parameter.id)])

    def accept_certificate(self, certificate):
        action = certificate.with_user(self.admin).action_accept()
        if action.get("res_model") == MODEL_ONBOARDING_ACCEPT:
            action = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()
        return action

    def count_certificate_accepts(self):
        """Count the calls that accept a staged certificate, which still run."""
        records = type(self.env[MODEL_ONBOARDING_STAGED_RECORD])
        return self.startPatcher(
            patch.object(records, "_accept_certificate", autospec=True, side_effect=records._accept_certificate)
        )

    def lab_certificate(self, staged):
        return self.env[MODEL_ACCREDITATION_CERTIFICATE].browse(staged.record_id).with_context(lang="en_US")

    def test_accepting_the_certificate_writes_its_complete_lines(self):
        certificate, lines = self.stage()
        self.assertEqual(lines.mapped("scope_line_complete"), [True, True, True, False])

        action = certificate.with_user(self.admin).action_accept()
        wizard = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id)
        result = wizard.action_confirm()

        self.assertEqual(
            (result["params"]["type"], result["params"]["message"]),
            ("warning", "Scope lines stay to review: 1 need a parameter and a sample type."),
        )
        scope = self.lab_certificate(certificate).scope_line_ids
        self.assertEqual(len(scope), 3)
        self.assertFalse(scope.filtered("to_confirm"))
        self.assertEqual(
            [(line.method_id.code, line.parameter_ids.name, line.sample_type_ids.name) for line in scope],
            [
                ("ZZ 9821-1", "Freezing point", MATERIAL),
                ("ZZ 9821-2", "Density", MATERIAL),
                ("ZZ 9821-3", "Kinematic viscosity", MATERIAL),
            ],
        )
        self.assertEqual(lines.mapped("state"), ["accepted"] * 3 + ["to_review"])
        self.assertEqual(lines[:3].mapped("record_id"), scope.ids)
        self.assertFalse(self.env[MODEL_TEST_PARAMETER].search([("name", "=", "Appearance")]))

    def test_main_group_is_asked_once(self):
        certificate, _lines = self.stage()

        action = certificate.with_user(self.admin).action_accept()

        self.assertEqual(action["res_model"], MODEL_ONBOARDING_ACCEPT)
        wizard = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id)
        self.assertTrue(wizard.main_group_needed)
        self.assertEqual(
            [line.partition(":")[0] for line in (wizard.asked_for or "").splitlines()], ["Testing Field", "Main Group"]
        )
        wizard.action_confirm()
        parameters = self.lab_certificate(certificate).scope_line_ids.parameter_ids
        self.assertEqual(len(parameters), 3)
        self.assertEqual(parameters.main_group_id, self.group)
        self.assertEqual(parameters.group_ids, self.group)

    def test_many_selected_ask_once(self):
        certificate, _lines = self.stage(ROWS[:3])
        staged = self.env[MODEL_ONBOARDING_STAGED_RECORD].search(
            [("run_id", "=", self.collection_run.id), ("state", "=", "to_review")]
        )
        self.assertEqual(len(staged), 11)

        action = staged.with_user(self.admin).action_accept()

        self.assertEqual(action["res_model"], MODEL_ONBOARDING_ACCEPT)
        wizard = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id)
        self.assertEqual((wizard.field_needed, wizard.main_group_needed), (True, True))
        self.assertEqual(wizard.action_confirm()["params"]["message"], "Staged records accepted: 11.")
        self.assertEqual(staged.mapped("state"), ["accepted"] * 11)
        self.assertEqual(len(self.lab_certificate(certificate).scope_line_ids), 3)
        methods = self.env[MODEL_TESTING_METHOD].search([("code", "like", "ZZ 9821-")])
        self.assertEqual(methods.field_id, self.field)

    def test_existing_parameter_is_linked(self):
        existing = self.env[MODEL_TEST_PARAMETER].create(
            {"name": "freezing point ", "main_group_id": self.group.id, "group_ids": [self.group.id]}
        )
        count = self.env[MODEL_TEST_PARAMETER].search_count([])
        certificate, _lines = self.stage(ROWS[:1])

        action = certificate.with_user(self.admin).action_accept()
        wizard = self.wizard(action, field_id=self.field.id)
        self.assertFalse(wizard.main_group_needed)
        wizard.action_confirm()

        self.assertEqual(self.lab_certificate(certificate).scope_line_ids.parameter_ids, existing)
        self.assertEqual(self.env[MODEL_TEST_PARAMETER].search_count([]), count)

    def test_same_line_twice_is_linked(self):
        lab_certificate = self.env[MODEL_ACCREDITATION_CERTIFICATE].create(
            {"code": CERTIFICATE_CODE, "issuing_body": "BoA"}
        )
        method = self.env[MODEL_TESTING_METHOD].create(
            {"code": "ZZ 9821-1", "name": "Determination of freezing point", "field_id": self.field.id}
        )
        parameter = self.env[MODEL_TEST_PARAMETER].create(
            {"name": "Freezing point", "main_group_id": self.group.id, "group_ids": [self.group.id]}
        )
        sample_type = self.env[MODEL_SAMPLE_TYPE].create({"name": MATERIAL})
        line = self.env[MODEL_ACCREDITATION_SCOPE_LINE].create(
            {
                "certificate_id": lab_certificate.id,
                "method_id": method.id,
                "parameter_ids": [parameter.id],
                "sample_type_ids": [sample_type.id],
            }
        )
        certificate, lines = self.stage(ROWS[:1])

        result = certificate.with_user(self.admin).action_accept()

        self.assertEqual(result["params"]["type"], "success")
        self.assertEqual((lines.state, lines.record_id), ("accepted", line.id))
        self.assertEqual(lab_certificate.scope_line_ids, line)

    def test_incomplete_line_is_refused_alone(self):
        certificate, lines = self.stage()
        incomplete = lines[3]

        action = incomplete.with_user(self.admin).action_accept()

        self.assertEqual(action["domain"], [("id", "in", incomplete.ids)])
        self.assertEqual(
            incomplete.error,
            f"Scope Line {incomplete.external_key} needs at least one parameter and one sample type.",
        )
        self.assertEqual((certificate | incomplete).mapped("state"), ["to_review"] * 2)
        self.assertFalse(self.env[MODEL_ACCREDITATION_CERTIFICATE].search([("code", "=", CERTIFICATE_CODE)]))
        self.assertFalse(self.env[MODEL_TESTING_METHOD].search([("code", "like", "ZZ 9821-")]))

    def test_a_line_with_a_match_to_confirm_stays_to_review(self):
        similar = self.lab_parameter("Freezing points")
        certificate, lines = self.stage(ROWS[:2])
        suggested = lines[0].parameter_record_ids
        self.assertEqual((suggested.record_id, suggested.match_suggested), (similar.id, True))

        action = certificate.with_user(self.admin).action_accept()
        result = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()

        self.assertEqual(
            result["params"]["message"], "Scope lines stay to review: 1 have suggested matches to confirm or clear."
        )
        self.assertEqual((certificate.state, lines.mapped("state")), ("accepted", ["to_review", "accepted"]))
        self.assertEqual(
            lines[0].error, "Confirm or clear the suggested matches of Test Parameter Freezing point first."
        )
        scope = self.lab_certificate(certificate).scope_line_ids
        self.assertEqual(scope.method_id.code, "ZZ 9821-2")

        suggested.with_user(self.admin).action_confirm_match()
        lines[0].with_user(self.admin).action_accept()

        self.assertEqual(lines[0].state, "accepted")
        line = self.env[MODEL_ACCREDITATION_SCOPE_LINE].browse(lines[0].record_id)
        self.assertEqual(line.parameter_ids, similar)
        self.assertEqual(similar.with_context(lang="en_US").name, "Freezing points")

    def test_a_refused_line_leaves_the_certificate_and_its_other_lines_accepted(self):
        deleted = self.lab_parameter("Density")
        certificate, lines = self.stage(ROWS[:3])
        density = lines[1].parameter_record_ids
        self.assertEqual((density.record_id, density.action), (deleted.id, "link"))
        deleted.unlink()
        staged = self.run_records()
        accepts = self.count_certificate_accepts()

        action = staged.with_user(self.admin).action_accept()
        self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()

        self.assertEqual(accepts.call_count, 1)
        self.assertEqual(
            (certificate.state, lines.mapped("state")), ("accepted", ["accepted", "to_review", "accepted"])
        )
        self.assertEqual(lines[1].error, "The matched record no longer exists. Set the match again.")
        scope = self.lab_certificate(certificate).scope_line_ids
        self.assertEqual(scope.method_id.mapped("code"), ["ZZ 9821-1", "ZZ 9821-3"])

    def test_lines_of_a_refused_certificate_accept_it_once(self):
        certificate, lines = self.stage(ROWS[:3], valid_from="2027-01-01", valid_until="2026-01-01")
        accepts = self.count_certificate_accepts()

        action = lines.with_user(self.admin).action_accept()
        result = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()

        self.assertEqual(accepts.call_count, 1)
        self.assertEqual(self.env[MODEL_ONBOARDING_STAGED_RECORD].search(result["domain"]), lines)
        message = f"The first valid day of certificate {CERTIFICATE_CODE} cannot be after its last valid day."
        self.assertEqual(lines.mapped("error"), [message] * 3)
        self.assertEqual((certificate | lines).mapped("state"), ["to_review"] * 4)

    def test_selected_lines_accept_their_certificate_without_its_other_lines(self):
        certificate, lines = self.stage(ROWS[:3])
        selected = lines[0] | lines[2]
        accepts = self.count_certificate_accepts()

        action = selected.with_user(self.admin).action_accept()
        result = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()

        self.assertEqual(
            (result["params"]["type"], result["params"]["message"]), ("success", "Staged records accepted: 2.")
        )
        self.assertEqual(accepts.call_count, 1)
        self.assertEqual(
            (certificate.state, lines.mapped("state")), ("accepted", ["accepted", "to_review", "accepted"])
        )
        scope = self.lab_certificate(certificate).scope_line_ids
        self.assertEqual(scope.method_id.mapped("code"), ["ZZ 9821-1", "ZZ 9821-3"])
        # The methods of the certificate's scope are accepted with it, the one of the line left out included.
        methods = certificate.child_ids.filtered(lambda child: child.kind == KIND_TESTING_METHOD)
        self.assertEqual(methods.mapped("state"), ["accepted"] * 3)
        self.assertFalse(self.env[MODEL_TEST_PARAMETER].search([("name", "=", "Density")]))

    def test_a_line_refused_for_its_own_reason_leaves_the_others_selected_accepted(self):
        deleted = self.lab_parameter("Freezing point")
        certificate, lines = self.stage(ROWS[:3])
        deleted.unlink()

        action = lines.with_user(self.admin).action_accept()
        result = self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()

        self.assertEqual(self.env[MODEL_ONBOARDING_STAGED_RECORD].search(result["domain"]), lines[0])
        self.assertEqual(lines[0].error, "The matched record no longer exists. Set the match again.")
        self.assertEqual(
            (certificate.state, lines.mapped("state")), ("accepted", ["to_review", "accepted", "accepted"])
        )

    def test_bilingual_names(self):
        certificate, lines = self.stage(ROWS[:1])

        action = certificate.with_user(self.admin).action_accept()
        self.wizard(action, field_id=self.field.id, main_group_id=self.group.id).action_confirm()

        line = self.env[MODEL_ACCREDITATION_SCOPE_LINE].browse(lines.record_id)
        self.assertEqual(line.sample_type_ids.with_context(lang="en_US").name, MATERIAL)
        self.assertEqual(line.sample_type_ids.with_context(lang="vi_VN").name, MATERIAL_VI)
        self.assertEqual(line.parameter_ids.with_context(lang="en_US").name, "Freezing point")
        self.assertEqual(line.parameter_ids.with_context(lang="vi_VN").name, "Nhiệt độ kết tinh")

    def test_accepting_a_line_writes_its_way_and_applicability(self):
        certificate, lines = self.stage(ROWS[:1], limit="0,60 mg/kg")

        self.accept_certificate(certificate)

        self.assertEqual(lines.state, "accepted")
        parameter = self.lab_certificate(certificate).scope_line_ids.parameter_ids
        way = self.ways(parameter)
        self.assertEqual(
            (way.method_id.code, way.department_id, way.subcontractor_id, way.active),
            ("ZZ 9821-1", self.department, self.env[MODEL_SUBCONTRACTOR], True),
        )
        applicability = self.applicabilities(parameter)
        self.assertEqual(
            (applicability.parameter_method_id, applicability.sample_type_id.name, applicability.is_default),
            (way, MATERIAL, True),
        )
        self.assertEqual((unit_key(applicability.unit_id.name), applicability.loq), ("mg/kg", 0.6))
        self.assertFalse(applicability.lod)

    def test_an_existing_way_and_applicability_are_kept(self):
        parameter, method, sample_type = self.laboratory_needs()
        other = self.env[MODEL_DEPARTMENT].create({"name": "Other department"})
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": parameter.id, "method_id": method.id, "department_id": other.id}
        )
        applicability = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].create(
            {
                "parameter_method_id": way.id,
                "sample_type_id": sample_type.id,
                "unit_id": self.percent.id,
                "is_default": True,
            }
        )
        certificate, lines = self.stage(ROWS[:1], limit="0,60 mg/kg")

        self.accept_certificate(certificate)

        self.assertEqual(lines.state, "accepted")
        self.assertEqual(self.ways(parameter), way)
        self.assertEqual(self.applicabilities(parameter), applicability)
        self.assertEqual(applicability.unit_id, self.percent)

    def test_a_subcontracted_way_is_not_reused(self):
        parameter, method, _sample_type = self.laboratory_needs()
        subcontractor = self.env[MODEL_SUBCONTRACTOR].create({"name": "Scope subcontractor"})
        subcontracted = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": parameter.id, "method_id": method.id, "subcontractor_id": subcontractor.id}
        )
        certificate, _lines = self.stage(ROWS[:1])

        self.accept_certificate(certificate)

        in_house = self.ways(parameter) - subcontracted
        self.assertEqual(in_house.department_id, self.department)

    def test_a_second_default_is_not_created(self):
        parameter, _method, sample_type = self.laboratory_needs()
        elsewhere = self.env[MODEL_TESTING_METHOD].create(
            {"code": "ZZ 9821-9", "name": "Another method", "field_id": self.field.id}
        )
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": parameter.id, "method_id": elsewhere.id, "department_id": self.department.id}
        )
        default = self.env[MODEL_PARAMETER_METHOD_SAMPLE_TYPE].create(
            {
                "parameter_method_id": way.id,
                "sample_type_id": sample_type.id,
                "unit_id": self.percent.id,
                "is_default": True,
            }
        )
        certificate, _lines = self.stage(ROWS[:1])

        self.accept_certificate(certificate)

        created = self.applicabilities(parameter) - default
        self.assertEqual((created.unit_id, created.is_default, default.is_default), (self.unit, False, True))

    def test_a_line_without_a_unit_is_refused_with_its_needs(self):
        certificate, lines = self.stage(ROWS[:1], limit="0,60", ready=False)
        lines.department_id = self.department

        result = self.accept_certificate(certificate)

        self.assertEqual(result["params"]["message"], "Scope lines stay to review: 1 need a unit or a department.")
        self.assertEqual(lines.state, "to_review")
        self.assertEqual(lines.error, f"Pick the unit of Freezing point on {lines._describe()}.")
        self.assertEqual(lines.parameter_record_ids.state, "to_review")
        self.assertFalse(self.env[MODEL_TEST_PARAMETER].search([("name", "=", "Freezing point")]))

    def test_a_line_whose_ways_exist_needs_no_department(self):
        parameter, method, sample_type = self.laboratory_needs()
        self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": parameter.id, "method_id": method.id, "department_id": self.department.id}
        )
        _certificate, lines = self.stage(ROWS[:1], ready=False)
        lines.unit_id = self.unit

        result = lines.with_user(self.admin).action_accept()

        self.assertEqual(result["params"]["type"], "success")
        self.assertEqual(lines.state, "accepted")
        self.assertEqual(self.applicabilities(parameter).sample_type_id, sample_type)

    def test_lines_missing_the_department_are_asked_it_once(self):
        _certificate, lines = self.stage(ROWS[:2], ready=False)
        lines.unit_id = self.unit

        action = lines.with_user(self.admin).action_accept()

        wizard = self.wizard(
            action, field_id=self.field.id, main_group_id=self.group.id, department_id=self.department.id
        )
        self.assertTrue(wizard.department_needed)
        wizard.action_confirm()
        self.assertEqual(lines.mapped("state"), ["accepted"] * 2)
        self.assertEqual(lines.department_id, self.department)
        ways = self.env[MODEL_PARAMETER_METHOD].search([("method_id.code", "like", "ZZ 9821-")])
        self.assertEqual((len(ways), ways.department_id), (2, self.department))

    def test_a_lod_greater_than_the_loq_refuses_the_whole_line(self):
        certificate, lines = self.stage(ROWS[:1], limit="0,60 mg/kg")
        lines.limit_ids.write({"lod": 5.0, "loq": 1.0})

        self.accept_certificate(certificate)

        self.assertEqual(lines.state, "to_review")
        self.assertIn("LOD cannot be greater than LOQ.", lines.error or "")
        self.assertFalse(self.env[MODEL_TEST_PARAMETER].search([("name", "=", "Freezing point")]))
        self.assertFalse(self.env[MODEL_PARAMETER_METHOD].search([("method_id.code", "=", "ZZ 9821-1")]))

    def test_lines_with_the_same_parameter_method_and_sample_type_share_one_way(self):
        rows = (ROWS[0], ("ZZ 9821-1", "Freezing point by automatic apparatus", ROWS[0][2]))
        certificate, lines = self.stage(rows, limit="0,60 mg/kg")

        self.accept_certificate(certificate)

        self.assertEqual(lines.mapped("state"), ["accepted"] * 2)
        parameter = self.env[MODEL_TEST_PARAMETER].search([("name", "=", "Freezing point")])
        self.assertEqual((len(self.ways(parameter)), len(self.applicabilities(parameter))), (1, 1))
