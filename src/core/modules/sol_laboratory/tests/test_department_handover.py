from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tests.form import M2MProxy

from .request_case import RequestCase
from .signing_ready import SIGNATURE_PNG, sign_shown
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_TEST_CODE
from odoo.addons.sol_laboratory.constants.xml_ids import SAMPLE_LABEL_REPORT
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

# What sample delivery staff may do in the central store, as the demo staff may.
STAFF_PERMISSIONS = (
    "test_request_read_all",
    "sample_read_all",
    "sample_handover_read_all",
    "sample_handover_create_all",
)
SCANNER_PERMISSIONS = ("sample_read_all", "sample_handover_read_own_department", "sample_handover_edit_own_department")


@tagged("post_install", "-at_install")
class TestDepartmentHandover(RequestCase):
    """A received sample waits in the central store until sample delivery staff print its label and hand it over to
    each department that tests it; each handover is delivering until the department scans the label."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.microbiology = cls.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        coliforms = cls.create_parameter("Coliforms", cls.group)
        way = cls.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": coliforms.id, "method_id": cls.method.id, "department_id": cls.microbiology.id}
        )
        cls.offer(coliforms, cls.sample_type, way)
        cls.env[MODEL_SAMPLE_TEST].create({"sample_id": cls.sample.id, "parameter_id": coliforms.id})
        cls.staff = cls.person("Vo Van Tai", "tai.store", STAFF_PERMISSIONS)
        cls.outsider_department = cls.env[MODEL_DEPARTMENT].create({"name": "Pharmacy"})

    @classmethod
    def person(cls, name, login, permissions, department=None):
        return cls.env[MODEL_PERSON].create(
            {
                "name": name,
                "login": login,
                "department_id": department.id if department else False,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
                            for code in permissions
                        ]
                    )
                ],
            }
        )

    def receive(self, sample=None):
        sample = sample or self.sample
        sample.with_user(self.env.ref("sol_laboratory.person_administrator").user_id).action_receive(
            2, self.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )
        return sample

    def print_label(self, sample):
        self.env["ir.actions.report"]._render_qweb_html(SAMPLE_LABEL_REPORT, sample.ids)

    def signed(self, sample):
        sign_shown(self.handover_for(sample), SIGNATURE_PNG)

    def hand_over_as_staff(self, samples, department):
        return self.env[MODEL_SAMPLE_HANDOVER].with_user(self.staff.user_id).hand_over(samples.ids, department.id)

    def queued_tasks(self, sample):
        return self.env[MODEL_TASK].search(
            [("type_id.code", "=", SAMPLE_TEST_CODE), ("document_id", "in", sample.test_ids.ids)]
        )

    def test_receiving_a_sample_creates_no_handover_and_no_testing_task(self):
        sample = self.receive()

        self.assertEqual(sample.status, "received")
        self.assertFalse(sample.handover_ids)
        self.assertFalse(self.queued_tasks(sample))

    def test_a_label_prints_only_for_a_received_sample(self):
        self.signed(self.sample)
        for status in ("expected", "collecting"):
            self.sample.status = status
            with self.subTest(status=status), self.assertRaisesRegex(UserError, "only for a received sample"):
                self.print_label(self.sample)
        self.assertFalse(self.sample.label_printed_at)

        self.sample.status = "expected"
        self.receive()
        self.print_label(self.sample)

        self.assertTrue(self.sample.label_printed_at)

    def test_print_labels_of_a_request_marks_its_received_samples_printed(self):
        self.signed(self.sample)
        self.receive()

        self.request.action_print_labels()

        self.assertTrue(self.sample.label_printed_at)

    def test_the_handover_dialog_prints_labels_without_the_document_layout(self):
        # An administrator of a company with no document layout gets the labels, not Odoo's layout configurator.
        self.env.company.external_report_layout_id = False
        self.signed(self.sample)
        sample = self.receive()
        wizard = self.env[MODEL_DEPARTMENT_HANDOVER].create({"sample_ids": [Command.set(sample.ids)]})

        action = wizard.action_print_label()

        self.assertEqual(action["type"], "ir.actions.report")
        self.assertTrue(sample.label_printed_at)

    def test_handing_over_an_unlabelled_sample_or_to_a_department_that_tests_none_of_it_is_refused(self):
        sample = self.receive()

        with self.assertRaisesRegex(UserError, "Print the label"):
            self.hand_over_as_staff(sample, self.department)
        sample._mark_labels_printed()
        with self.assertRaisesRegex(UserError, "tests none of the parameters"):
            self.hand_over_as_staff(sample, self.outsider_department)
        self.hand_over_as_staff(sample, self.department)
        with self.assertRaisesRegex(UserError, "already handed over"):
            self.hand_over_as_staff(sample, self.department)

        self.assertEqual(sample.handover_ids.department_id, self.department)

    def test_a_handover_delivers_until_the_department_scans_and_the_first_receipt_puts_the_sample_in_department(self):
        sample = self.receive()
        sample._mark_labels_printed()
        chemistry = self.hand_over_as_staff(sample, self.department)
        microbiology = self.hand_over_as_staff(sample, self.microbiology)
        chemist = self.person("Nguyen Van An", "an.store", SCANNER_PERMISSIONS, self.department)
        microbiologist = self.person("Tran Thi Binh", "binh.store", SCANNER_PERMISSIONS, self.microbiology)

        self.assertEqual((chemistry.status, microbiology.status), ("delivering", "delivering"))
        self.assertEqual(sample.status, "received")
        self.env[MODEL_SAMPLE_HANDOVER].with_user(chemist.user_id).receive_by_label(sample.code)

        self.assertEqual((chemistry.status, microbiology.status), ("received", "delivering"))
        self.assertEqual(sample.status, "in_department")
        self.assertEqual(self.queued_tasks(sample).department_id, self.department)
        self.env[MODEL_SAMPLE_HANDOVER].with_user(microbiologist.user_id).receive_by_label(sample.code)

        self.assertEqual(microbiology.status, "received")
        self.assertEqual(sample.status, "in_department")
        self.assertEqual(len(sample.handover_ids), 2)

    def test_the_web_wizard_hands_each_selected_sample_to_every_department_that_still_tests_it(self):
        sample = self.receive()
        other = self.create_request().sample_ids
        other.request_id.action_confirm()
        self.receive(other)
        (sample | other)._mark_labels_printed()
        wizards = self.env[MODEL_DEPARTMENT_HANDOVER].with_user(self.staff.user_id)

        both = wizards.create({"sample_ids": [Command.set((sample | other).ids)]})

        self.assertEqual(both.department_ids, self.department | self.microbiology)
        both.action_confirm()
        self.assertEqual(sample.handover_ids.department_id, self.department | self.microbiology)
        self.assertEqual(other.handover_ids.department_id, self.department)

    def test_the_web_wizard_leaves_out_departments_that_have_the_sample(self):
        sample = self.receive()
        sample._mark_labels_printed()
        self.hand_over_as_staff(sample, self.department)
        wizards = self.env[MODEL_DEPARTMENT_HANDOVER].with_user(self.staff.user_id)

        opened = Form(wizards.with_context(active_model=sample._name, active_ids=sample.ids))
        chosen = Form(wizards)
        self.assertFalse(chosen.department_ids)
        assert_instance(chosen.sample_ids, M2MProxy).add(sample)

        self.assertEqual(opened.save().department_ids, self.microbiology)
        wizard = chosen.save()
        self.assertEqual(wizard.department_ids, self.microbiology)
        wizard.action_confirm()
        self.assertEqual(sample.handover_ids.department_id, self.department | self.microbiology)

    def test_hand_over_is_refused_up_front_for_samples_with_no_department_left(self):
        sample = self.receive()
        other = self.create_request().sample_ids
        other.request_id.action_confirm()
        self.receive(other)
        (sample | other)._mark_labels_printed()
        self.hand_over_as_staff(sample, self.department)
        samples = self.env[MODEL_SAMPLE].with_user(self.staff.user_id)

        opened = samples.browse((sample | other).ids).action_open_department_handover()
        self.assertEqual(opened["res_model"], MODEL_DEPARTMENT_HANDOVER)
        self.assertEqual(opened["context"], {"active_model": MODEL_SAMPLE, "active_ids": (sample | other).ids})

        self.hand_over_as_staff(sample, self.microbiology)
        self.assertFalse(sample.awaiting_handover)
        with self.assertRaisesRegex(UserError, f"No department is left to hand {sample.code} over to."):
            samples.browse((sample | other).ids).action_open_department_handover()

    def test_a_person_who_may_not_hand_samples_over_is_refused(self):
        sample = self.receive()
        sample._mark_labels_printed()
        reader = self.person("Pham Van Doc", "doc.store", ("sample_read_all", "sample_handover_read_all"))

        with self.assertRaises(AccessError):
            self.env[MODEL_SAMPLE_HANDOVER].with_user(reader.user_id).hand_over(sample.ids, self.department.id)
        self.assertFalse(sample.handover_ids)
