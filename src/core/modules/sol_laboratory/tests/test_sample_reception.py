from lxml import etree

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.fields import Command
from odoo.tests import tagged

from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_ROLE,
    MODEL_SAMPLE,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_RECEIVE_MORE,
    MODEL_SAMPLE_TEST,
    MODEL_SUBCONTRACTOR,
    MODEL_TASK,
    MODEL_TASK_TYPE,
)
from odoo.addons.sol_laboratory.constants.tasks import SAMPLE_COLLECTION_CODE, SAMPLE_TEST_CODE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id, persisted_ids


@tagged("post_install", "-at_install")
class TestSampleReception(RequestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = cls.env.ref("sol_laboratory.person_administrator")
        cls.bottle = cls.env.ref("sol_laboratory.packaging_type_bottle")
        # Samples are received once their request is confirmed.
        cls.request.action_confirm()
        permission = "sol_laboratory.permission_{}"
        cls.receptionist = cls.env[MODEL_PERSON].create(
            {
                "name": "Sample Receptionist",
                "login": "sample.receptionist",
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(cls.env.ref(permission.format(name)))
                            for name in (
                                "test_request_read_all",
                                "sample_read_all",
                                "sample_handover_create_all",
                                "sample_test_read_all",
                            )
                        ]
                    )
                ],
            }
        )
        cls.scanner_role = cls.env[MODEL_ROLE].create(
            {
                "code": "scanner",
                "name": "Scanner",
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(cls.env.ref(permission.format(name)))
                            for name in (
                                "sample_read_all",
                                "sample_handover_read_own_department",
                                "sample_handover_edit_own_department",
                            )
                        ]
                    )
                ],
            }
        )

    def department_person(self, name, login, department):
        return self.env[MODEL_PERSON].create(
            {
                "name": name,
                "login": login,
                "department_id": department.id,
                "role_ids": [Command.set(persisted_ids(self.scanner_role))],
            }
        )

    def receive(self, count, condition, **kwargs):
        """Receive the sample at the counter with its physical samples, in bottles, and its condition."""
        sample = self.sample.with_user(self.staff.user_id)
        sample.action_receive(count, self.bottle, condition, **kwargs)
        return sample

    def queued_tasks(self, sample):
        return self.env[MODEL_TASK].search(
            [
                ("type_id.code", "=", SAMPLE_TEST_CODE),
                ("document_model", "=", MODEL_SAMPLE_TEST),
                ("document_id", "in", sample.test_ids.ids),
            ]
        )

    def test_receptionist_records_receipt_without_general_sample_edit(self):
        self.sample.physical_state = False
        sample = self.sample.with_user(self.receptionist.user_id)

        sample.write(
            {
                "physical_state": "liquid",
                "received_count": 2,
                "packaging_type_id": self.bottle.id,
                "condition": "good",
                "storage_location": "Fridge 2, shelf B",
            }
        )
        sample.action_receive_entered()

        self.assertEqual(sample.status, "received")
        self.assertEqual(sample.physical_state, "liquid")
        self.assertEqual((sample.received_count, sample.packaging_type_id), (2, self.bottle))
        self.assertEqual(sample.storage_location, "Fridge 2, shelf B")
        self.assertEqual(sample.received_by_id, self.receptionist)
        self.assertTrue(sample.received_at)
        self.assertEqual(self.request.status, "sample_received")

    def test_receptionist_can_receive_more_of_an_on_hold_sample(self):
        sample = self.receive(1, "insufficient").with_user(self.receptionist.user_id)

        sample.write({"received_count": 1, "packaging_type_id": self.bottle.id, "storage_location": "Fridge 2"})
        sample.action_receive_more_entered()

        self.assertEqual(sample.status, "received")
        self.assertEqual(sample.storage_location, "Fridge 2")
        self.assertEqual(sample.received_by_id, self.receptionist)

    def test_receive_more_previews_the_receipt_and_requires_sufficient_material(self):
        sample = self.receive(1, "insufficient").with_user(self.receptionist.user_id)
        action = sample.action_open_receive_more()
        self.assertEqual(action["res_model"], MODEL_SAMPLE_RECEIVE_MORE)
        wizard = (
            self.env[MODEL_SAMPLE_RECEIVE_MORE]
            .with_user(self.receptionist.user_id)
            .with_context(**action["context"])
            .create({"received_count": 3})
        )

        self.assertEqual(wizard.sample_id, sample)
        self.assertEqual((sample.received_count, sample.condition, sample.status), (1, "insufficient", "on_hold"))
        with self.assertRaisesRegex(UserError, "Confirm that the sample is now sufficient"):
            wizard.action_confirm()
        wizard.sufficient = True
        wizard.action_confirm()

        self.assertEqual((sample.received_count, sample.condition, sample.status), (3, "good", "received"))
        self.assertEqual(sample.packaging_type_id, self.bottle)

    def test_receptionist_cannot_write_other_sample_fields_or_forge_receipt(self):
        sample = self.sample.with_user(self.receptionist.user_id)
        for values in (
            {"received_count": 2, "packaging_type_id": self.bottle.id, "note": "Changed notes"},
            {"sample_type_id": self.sample_type.id},
            {"regulation_id": False},
            {"test_ids": [Command.clear()]},
            {"status": "received"},
            {"received_at": fields.Datetime.now()},
        ):
            with self.subTest(values=values), self.assertRaises(AccessError):
                sample.write(values)
        self.assertFalse(sample.received_count or sample.packaging_type_id)
        self.assertEqual(sample.status, "expected")
        self.assertFalse(sample.received_at)

    def test_receptionist_cannot_change_intake_values_after_receipt(self):
        sample = self.receive(2, "good").with_user(self.receptionist.user_id)
        with self.assertRaises(AccessError):
            sample.write({"received_count": 1, "packaging_type_id": self.bottle.id})

    def test_receptionist_form_offers_receipt_and_locks_general_fields(self):
        sample = self.sample.with_user(self.receptionist.user_id)
        view = self.env.ref("sol_laboratory.view_medilab_sample_form")
        arch = etree.fromstring(sample.get_view(persisted_id(view))["arch"])

        self.assertNotEqual(arch.get("edit"), "False")
        self.assertTrue(arch.xpath(".//button[@name='action_receive_entered']"))
        self.assertTrue(arch.xpath(".//button[@name='action_open_receive_more']"))
        self.assertFalse(arch.xpath(".//button[@name='action_dispose']"))
        self.assertEqual(arch.xpath("string(.//field[@name='note']/@readonly)"), "1")
        self.assertEqual(sample.lock_take(), {"taken": True})
        sample.lock_release("cancelled")

    def test_department_sample_editor_sees_request_and_sample_type_readonly(self):
        editor = self.env.ref("sol_laboratory.permission_sample_edit_all")
        self.scanner_role.permission_ids = [Command.link(persisted_id(editor))]
        head = self.department_person("Department head", "sample.department.head", self.department)
        sample = self.sample.with_user(head.user_id)
        view = self.env.ref("sol_laboratory.view_medilab_sample_form")
        arch = etree.fromstring(sample.get_view(persisted_id(view))["arch"])

        for name in ("request_id", "sample_type_id", "regulation_id"):
            with self.subTest(field=name):
                self.assertEqual(arch.xpath(f".//field[@name='{name}']/@readonly"), ["1"])

    def test_good_receipt_hands_the_sample_to_nobody_and_a_scan_after_the_handover_queues_each_in_house_test(self):
        subcontractor_id, _name = self.env[MODEL_SUBCONTRACTOR].name_create("Outside Lab")
        outside = self.create_parameter("Arsenic (As)", self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": outside.id,
                "method_id": self.method.id,
                "subcontractor_id": subcontractor_id,
            }
        )
        self.offer(outside, self.sample_type, way)
        self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": outside.id})

        sample = self.receive(2, "good", storage_location="Fridge 2, shelf B")

        self.assertEqual(sample.status, "received")
        self.assertEqual((sample.received_count, sample.packaging_type_id), (2, self.bottle))
        self.assertEqual(sample.storage_location, "Fridge 2, shelf B")
        self.assertTrue(sample.received_at)
        self.assertEqual(sample.received_by_id, self.staff)
        self.assertFalse(sample.handover_ids)
        self.assertFalse(self.queued_tasks(sample))
        self.hand_over(sample)
        self.assertEqual(sample.handover_ids.department_id, self.department)

        insider = self.department_person("Nguyen Van An", "an.scan", self.department)
        self.env[MODEL_SAMPLE_HANDOVER].with_user(insider.user_id).receive_by_label(sample.code)
        in_house = sample.test_ids.filtered(lambda test: test.parameter_id == self.parameter)
        tasks = self.queued_tasks(sample)
        self.assertEqual(tasks.mapped("document_id"), [in_house.id])
        self.assertEqual(tasks.status, "open")
        self.assertEqual(tasks.department_id, self.department)
        self.env[MODEL_SAMPLE_HANDOVER].with_user(insider.user_id).receive_by_label(sample.code)
        self.assertEqual(self.queued_tasks(sample), tasks)

    def test_an_unusable_sample_is_rejected_and_gets_no_testing_task(self):
        sample = self.receive(1, "unusable", condition_note="The bottle cracked and the sample leaked.")

        self.assertEqual(sample.status, "rejected")
        self.assertEqual(sample.condition_note, "The bottle cracked and the sample leaked.")
        self.assertFalse(
            self.env[MODEL_TASK].search(
                [
                    ("type_id.code", "=", SAMPLE_TEST_CODE),
                    ("document_model", "=", MODEL_SAMPLE_TEST),
                    ("document_id", "in", sample.test_ids.ids),
                ]
            )
        )
        self.assertFalse(sample.handover_ids)

    def test_receiving_the_first_sample_moves_the_request_to_sample_received(self):

        self.receive(2, "good")

        self.assertEqual(self.request.status, "sample_received")

    def test_a_sample_without_its_physical_state_is_not_received(self):
        self.sample.physical_state = False

        with self.assertRaisesRegex(UserError, "solid, liquid, gas or semi-solid"):
            self.receive(2, "good")

    def test_an_unusable_or_insufficient_sample_is_never_received_first(self):
        for condition in ("unusable", "insufficient"):
            with self.subTest(condition=condition):
                sample = self.sample.copy({"request_id": self.request.id})
                sample.with_user(self.staff.user_id).action_receive(1, self.bottle, condition, condition_note="Leaked.")

                self.assertEqual(sample.status, "rejected" if condition == "unusable" else "on_hold")
                self.assertFalse(sample.received_at)
                self.assertFalse(sample.received_by_id)
                self.assertEqual(self.request.status, "confirmed")

    def test_rejecting_a_sample_without_its_reason_is_refused(self):
        with self.assertRaises(UserError):
            self.receive(1, "unusable")

    def test_insufficient_receipt_holds_the_sample_and_tells_the_head(self):
        head = self.env[MODEL_PERSON].create(
            {"name": "Le Thi Hoa", "login": "hoa.le", "department_id": self.department.id}
        )
        head.user_id.notification_type = "inbox"
        self.department.manager_id = head.employee_id
        other = self.env[MODEL_DEPARTMENT].create({"name": "Reception"})
        other.manager_id = self.env[MODEL_PERSON].create({"name": "Do Van Khac", "login": "khac.do"}).employee_id

        sample = self.receive(1, "insufficient", condition_note="Below the minimum amount.")

        self.assertEqual(sample.status, "on_hold")
        self.assertFalse(
            self.env[MODEL_TASK].search(
                [("type_id.code", "=", SAMPLE_TEST_CODE), ("document_id", "in", sample.test_ids.ids)]
            )
        )
        message = self.env["mail.message"].search([("model", "=", sample._name), ("res_id", "=", sample.id)])
        self.assertEqual(message.subtype_id, self.env.ref("sol_laboratory.event_sample_insufficient"))
        self.assertEqual(message.notification_ids.res_partner_id, head.user_id.partner_id)

    def test_the_head_of_department_asks_to_collect_again_and_one_task_is_queued(self):
        head = self.head_of(self.department)
        delivery_role = self.env[MODEL_ROLE].create({"code": "collector", "name": "Sample delivery staff"})
        collector = self.env[MODEL_PERSON].create(
            {"name": "Pham Van Giao", "login": "giao.collect", "role_ids": [Command.set(persisted_ids(delivery_role))]}
        )
        task_type = self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
        task_type.write({"route": "person", "role_id": False})
        sample = self.receive(1, "insufficient")

        with self.assertRaises(UserError):
            sample.with_user(head.user_id).action_request_recollection()
        task_type.write({"route": "role", "role_id": delivery_role.id})
        with self.assertRaises(UserError):
            sample.action_request_recollection()
        sample.with_user(head.user_id).action_request_recollection()

        self.assertEqual(sample.recollection_requested_by_id, head)
        self.assertTrue(sample.recollection_requested_at)
        tasks = self.env[MODEL_TASK].search(
            [("type_id.code", "=", SAMPLE_COLLECTION_CODE), ("document_id", "=", sample.id)]
        )
        self.assertEqual(len(tasks), 1)
        self.assertFalse(tasks.assignee_id)
        self.assertTrue(tasks.with_user(collector.user_id).in_my_queue)
        with self.assertRaises(UserError):
            sample.with_user(head.user_id).action_request_recollection()

    def test_more_sample_receives_it_for_a_handover(self):
        sample = self.receive(1, "insufficient")

        sample.action_receive_more(1, self.bottle)

        self.assertEqual(sample.status, "received")
        self.assertEqual(sample.received_by_id, self.staff)
        self.assertEqual(self.request.status, "sample_received")
        self.assertFalse(sample.handover_ids)
        self.hand_over(sample)
        insider = self.department_person("Nguyen Van An", "an.scan", self.department)
        self.env[MODEL_SAMPLE_HANDOVER].with_user(insider.user_id).receive_by_label(sample.code)
        self.assertTrue(self.queued_tasks(sample))

    def test_a_held_sample_is_cancelled_with_its_request_and_is_not_collected_again(self):
        sample = self.receive(1, "insufficient")
        task = self.env[MODEL_TASK].create(
            {
                "type_id": self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1).id,
                "name": f"Collect {sample.code} again",
                "assignee_id": self.staff.id,
                "document_model": MODEL_SAMPLE,
                "document_id": sample.id,
            }
        )

        self.request.action_cancel()

        self.assertEqual(sample.status, "cancelled")
        self.assertEqual(task.status, "cancelled")

    def test_two_handovers_show_which_department_received_the_sample(self):
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        parameter = self.create_parameter("Coliforms", self.group)
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": parameter.id,
                "method_id": self.method.id,
                "department_id": microbiology.id,
            }
        )
        self.offer(parameter, self.sample_type, way)
        self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": parameter.id})
        chemist = self.department_person("Nguyen Van An", "an.scan", self.department)
        sample = self.receive(1, "good")
        self.hand_over(sample)

        self.env[MODEL_SAMPLE_HANDOVER].with_user(chemist.user_id).receive_by_label(sample.code)

        self.assertEqual(set(sample.handover_ids.department_id.ids), {self.department.id, microbiology.id})
        received = sample.handover_ids.filtered("received_at")
        self.assertEqual(received.department_id, self.department)
        self.assertEqual(len(sample.handover_ids), 2)
        tasks = self.queued_tasks(sample)
        self.assertEqual(tasks.department_id, self.department)
        self.assertEqual(self.env[MODEL_SAMPLE_TEST].browse(tasks.mapped("document_id")).parameter_id, self.parameter)

    def test_only_the_department_can_scan_the_sample_label(self):
        sample = self.receive(1, "good")
        self.hand_over(sample)
        insider = self.department_person("Nguyen Van An", "an.scan", self.department)
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        outsider = self.department_person("Tran Thi Binh", "binh.scan", microbiology)

        handover = self.env[MODEL_SAMPLE_HANDOVER].with_user(insider.user_id).receive_by_label(sample.code)

        self.assertEqual(handover.received_by_id, insider)
        self.assertEqual(handover.department_id, self.department)
        with self.assertRaises(UserError):
            self.env[MODEL_SAMPLE_HANDOVER].with_user(outsider.user_id).receive_by_label(sample.code)

    def test_a_department_receipt_is_recorded_only_by_scanning_the_label(self):
        sample = self.receive(1, "good")
        self.hand_over(sample)
        microbiology = self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        clerk = self.env[MODEL_PERSON].create(
            {
                "name": "Tran Thi Binh",
                "login": "binh.clerk",
                "department_id": microbiology.id,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(self.env[MODEL_PERMISSION], f"sol_laboratory.permission_{name}"))
                            for name in ("sample_read_all", "sample_handover_read_all", "sample_handover_edit_all")
                        ]
                    )
                ],
            }
        )
        handover = sample.handover_ids.with_user(clerk.user_id)

        with self.assertRaises(UserError):
            handover.write({"received_at": fields.Datetime.now(), "received_by_id": clerk.id})
        insider = self.department_person("Nguyen Van An", "an.scan", self.department)
        self.env[MODEL_SAMPLE_HANDOVER].with_user(insider.user_id).receive_by_label(sample.code)
        with self.assertRaises(UserError):
            handover.write({"department_id": microbiology.id})
        self.assertEqual((handover.department_id, handover.received_by_id), (self.department, insider))
