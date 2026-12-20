from unittest.mock import patch

from lxml import etree

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import Form, tagged
from odoo.tests.form import O2MProxy

from .scheduling_case import SchedulingCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_COLLECTION_FAILURE,
    MODEL_HANDOVER_RECORD,
    MODEL_MAIL_MESSAGE,
    MODEL_OVERTIME,
    MODEL_PACKAGING_TYPE,
    MODEL_PLANNING_BOARD,
    MODEL_ROLE,
    MODEL_SAMPLE,
    MODEL_TASK,
    MODEL_TASK_TYPE,
    MODEL_TEST_REPORT,
    MODEL_TEST_REQUEST,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.constants.notifications import (
    EVENT_TEST_REPORT_TO_POST,
    EVENT_TEST_REQUEST_COUNTER_RECEPTION,
)
from odoo.addons.sol_laboratory.constants.tasks import (
    REPORT_POST_TRIGGER,
    SAMPLE_COLLECTION_CODE,
    SAMPLE_RECEPTION_ACTION,
    SAMPLE_RECEPTION_CODE,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@tagged("post_install", "-at_install")
class TestAlternativeFlowFixes(SchedulingCase):
    """Covers the laboratory fixes from issue #989."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.packaging = cls.env[MODEL_PACKAGING_TYPE].create({"name": "Glass Bottle 989"})
        cls.delivery_role = cls.env[MODEL_ROLE].create({"name": "Delivery Staff 989", "code": "delivery_staff_989"})
        cls.delivery_person = cls.other_tester
        cls.delivery_person.role_ids |= cls.delivery_role
        cls.grant(
            cls.delivery_person,
            "sample.read.all",
            "sample.edit.all",
            "test_request.read.all",
            "handover_record.read.all",
            "handover_record.create.all",
            "handover_record.edit.all",
            "handover_record_sample.read.all",
            "handover_record_sample.create.all",
            "handover_record_sample.edit.all",
            "task.read.all",
            "task.edit.all",
        )
        cls.grant(cls.head, "overtime.create.all", "overtime.read.all")

    def test_planning_board_exposes_plan_overtime_to_authorized_head_only(self):
        board = self.env[MODEL_PLANNING_BOARD]
        head_data = board.with_user(self.head.user_id).get_planning_data(self.department.id)
        self.assertTrue(head_data["can_plan_overtime"])

        action = board.with_user(self.head.user_id).action_plan_overtime(self.tester.id)
        self.assertEqual(action["res_model"], MODEL_OVERTIME)
        self.assertEqual(action["target"], "new")
        self.assertEqual(action["context"]["default_person_id"], self.tester.id)

        with self.assertRaises(AccessError):
            board.with_user(self.tester.user_id).action_plan_overtime(self.tester.id)

    def test_overtime_form_wraps_reason_in_group(self):
        arch = self.env[MODEL_OVERTIME].get_view(
            view_id=self.env.ref("sol_laboratory.view_medilab_overtime_form").id, view_type="form"
        )["arch"]
        nodes = assert_instance(etree.fromstring(arch).xpath("//group//field[@name='reason']"), list)
        self.assertEqual(len(nodes), 1)

    def test_test_result_form_uses_withdraw_instead_of_retract(self):
        arch = self.env[MODEL_TEST_RESULT].get_view(
            view_id=self.env.ref("sol_laboratory.view_medilab_test_result_form").id, view_type="form"
        )["arch"]
        tree = etree.fromstring(arch)
        retract_buttons = assert_instance(tree.xpath("//button[@string='Retract']"), list)
        withdraw_buttons = assert_instance(tree.xpath("//button[@name='action_withdraw' and @string='Withdraw']"), list)
        self.assertFalse(retract_buttons)
        self.assertEqual(len(withdraw_buttons), 1)

    def test_task_queue_and_awaiting_lists_hide_lab_scheduling_columns_by_default(self):
        for xmlid in ("sol_laboratory.view_medilab_task_awaiting_list", "sol_laboratory.view_medilab_task_queue_list"):
            arch = self.env[MODEL_TASK].get_view(view_id=self.env.ref(xmlid).id, view_type="list")["arch"]
            tree = etree.fromstring(arch)
            for field_name in (
                "proposed_start",
                "proposed_end",
                "proposed_machine_id",
                "proposed_run_size",
                "proposed_previous_start",
                "location_display",
            ):
                nodes = assert_instance(tree.xpath(f"//field[@name='{field_name}']"), list)
                self.assertEqual(len(nodes), 1, f"{xmlid}:{field_name}")
                self.assertEqual(assert_instance(nodes[0], etree._Element).get("optional"), "hide", field_name)

    def test_direct_close_attributes_unclaimed_task_to_completing_person(self):
        reception_type = self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_RECEPTION_CODE)], limit=1)
        reception_type.role_id = self.delivery_role
        request = self.env[MODEL_TEST_REQUEST].create({"customer_id": self.customer.id})
        task = self.env[MODEL_TASK]._create_for_event(reception_type.trigger, document=request)
        self.assertFalse(task.assignee_id)

        self.env[MODEL_TASK].with_user(self.delivery_person.user_id)._close_for_document(
            request, SAMPLE_RECEPTION_ACTION
        )

        self.assertEqual(task.status, "done")
        self.assertEqual(task.assignee_id, self.delivery_person)
        finished = (
            self.env[MODEL_TASK]
            .with_user(self.delivery_person.user_id)
            .search([("id", "=", task.id), ("is_mine", "=", True), ("status", "=", "done")])
        )
        self.assertEqual(finished, task)

    def test_counter_reception_task_and_notification_lifecycle(self):
        reception_type = self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_RECEPTION_CODE)], limit=1)
        reception_type.role_id = self.delivery_role
        request = self.env[MODEL_TEST_REQUEST].create({"customer_id": self.customer.id})
        sample = self.env[MODEL_SAMPLE].create(
            {
                "request_id": request.id,
                "customer_sample_name": "Counter Sample 989",
                "sample_type_id": self.sample_type.id,
                "physical_state": "liquid",
            }
        )
        self.env["medilab.sample.test"].create({"sample_id": sample.id, "parameter_id": self.parameter.id})
        request.action_confirm()

        messages = self.env[MODEL_MAIL_MESSAGE]
        with patch.object(type(messages), "raise_event", autospec=True) as raised:
            request._create_counter_reception_task()

        task = self.env[MODEL_TASK].search(
            [
                ("document_model", "=", MODEL_TEST_REQUEST),
                ("document_id", "=", request.id),
                ("action", "=", SAMPLE_RECEPTION_ACTION),
            ]
        )
        self.assertEqual(len(task), 1)
        self.assertEqual(task.status, "open")
        notices = [call for call in raised.call_args_list if call.args[1] == EVENT_TEST_REQUEST_COUNTER_RECEPTION]
        self.assertEqual(len(notices), 1)
        self.assertIn(self.delivery_person.user_id.partner_id, notices[0].kwargs["partners"])

        # Receiving the sample closes the counter reception task and auto-creates a pre-filled draft handover record.
        sample.with_user(self.delivery_person.user_id).action_receive(2, self.packaging, "good")
        self.assertEqual(task.status, "done")
        self.assertEqual(task.assignee_id, self.delivery_person)

        draft = self.env[MODEL_HANDOVER_RECORD].search([("request_id", "=", request.id), ("status", "=", "draft")])
        self.assertEqual(len(draft), 1)
        self.assertEqual(draft.received_by_id, self.delivery_person)
        self.assertEqual(draft.handed_over_by_name, self.customer.partner_id.name)
        self.assertEqual(len(draft.sample_ids), 1)
        line = draft.sample_ids[0]
        self.assertEqual(line.sample_id, sample)
        self.assertEqual(line.actual_count, 2)
        self.assertEqual(line.physical_state, "liquid")
        self.assertEqual(line.packaging_type_id, self.packaging)
        self.assertEqual(line.condition, "good")

        # Manual handover record creation also pre-fills fields and lists already-received unsigned samples.
        draft.unlink()
        with Form(self.env[MODEL_HANDOVER_RECORD].with_user(self.delivery_person.user_id)) as form:
            self.assertEqual(form.received_by_id, self.delivery_person)
            form.request_id = request
            self.assertEqual(form.handed_over_by_name, self.customer.partner_id.name)
            self.assertEqual(len(form.sample_ids), 1)
            with assert_instance(form.sample_ids, O2MProxy).edit(0) as form_line:
                self.assertEqual(form_line.actual_count, 2)
                self.assertEqual(form_line.packaging_type_id, self.packaging)

    def counter_samples(self, count):
        request = self.env[MODEL_TEST_REQUEST].create({"customer_id": self.customer.id})
        samples = self.env[MODEL_SAMPLE].create(
            [
                {
                    "request_id": request.id,
                    "customer_sample_name": f"Counter Sample {number}",
                    "sample_type_id": self.sample_type.id,
                    "physical_state": "liquid",
                }
                for number in range(count)
            ]
        )
        return request, samples

    def test_counter_receipt_fills_the_draft_that_lists_the_sample_and_keeps_drafts_per_receiver(self):
        request, samples = self.counter_samples(4)
        records = self.env[MODEL_HANDOVER_RECORD]
        listing, newer = records.create(
            [
                {
                    "request_id": request.id,
                    "handed_over_by_name": "Customer",
                    "received_by_id": self.head.id,
                    "sample_ids": [Command.create({"sample_id": sample.id})],
                }
                for sample in (samples[0], samples[3])
            ]
        )
        samples.write({"received_count": 2, "packaging_type_id": self.packaging.id, "condition": "good"})

        records._ensure_counter_handover(request, samples[0], receiver=self.delivery_person)
        self.assertEqual(listing.sample_ids.sample_id, samples[0])
        self.assertEqual(listing.sample_ids.actual_count, 2)
        self.assertEqual(listing.sample_ids.condition, "good")
        self.assertEqual(newer.sample_ids.sample_id, samples[3])

        records._ensure_counter_handover(request, samples[1], receiver=self.head)
        self.assertEqual(newer.sample_ids.sample_id, samples[1] | samples[3])

        own = records._ensure_counter_handover(request, samples[2], receiver=self.delivery_person)
        self.assertEqual(own.received_by_id, self.delivery_person)
        self.assertEqual(own.sample_ids.sample_id, samples[2])
        self.assertEqual(records.search([("request_id", "=", request.id)]), listing | newer | own)

    def test_a_later_handover_starts_from_what_is_missing_not_the_receipt(self):
        _request, samples = self.counter_samples(1)
        sample = samples
        sample.write({"received_count": 2, "packaging_type_id": self.packaging.id, "condition": "good"})
        records = self.env[MODEL_HANDOVER_RECORD]
        self.assertEqual(records._sample_line_vals(sample)["actual_count"], 2)

        with patch.object(type(sample), "_signed_handover_lines", return_value=sample):
            self.assertEqual(records._sample_line_vals(sample), {"sample_id": sample.id})

    def test_sample_form_exposes_collection_failed_on_in_progress_collection_task(self):
        request = self.env[MODEL_TEST_REQUEST].create({"customer_id": self.customer.id})
        sample = self.env[MODEL_SAMPLE].create(
            {
                "request_id": request.id,
                "customer_sample_name": "Collection Sample 989",
                "sample_type_id": self.sample_type.id,
                "physical_state": "liquid",
            }
        )
        self.env["medilab.sample.test"].create({"sample_id": sample.id, "parameter_id": self.parameter.id})
        request.action_confirm()

        collection_type = self.env[MODEL_TASK_TYPE].search([("code", "=", SAMPLE_COLLECTION_CODE)], limit=1)
        task = self.env[MODEL_TASK].create(
            {
                "type_id": collection_type.id,
                "name": "Collect sample 989",
                "document_model": MODEL_SAMPLE,
                "document_id": sample.id,
                "assignee_id": self.delivery_person.id,
                "status": "assigned",
            }
        )
        task.with_user(self.delivery_person.user_id).action_start()

        as_staff = sample.with_user(self.delivery_person.user_id)
        self.assertTrue(as_staff.can_fail_collection)
        action = as_staff.action_open_collection_failure()
        self.assertEqual(action["res_model"], MODEL_COLLECTION_FAILURE)

        arch = self.env[MODEL_SAMPLE].get_view(
            view_id=self.env.ref("sol_laboratory.view_medilab_sample_form").id, view_type="form"
        )["arch"]
        nodes = assert_instance(etree.fromstring(arch).xpath("//button[@name='action_open_collection_failure']"), list)
        self.assertEqual(len(nodes), 1)

    def test_postal_delivery_notifies_sample_delivery_staff(self):
        posting_type = self.env[MODEL_TASK_TYPE].search([("trigger", "=", REPORT_POST_TRIGGER)], limit=1)
        posting_type.role_id = self.delivery_role
        request = self.env[MODEL_TEST_REQUEST].create({"customer_id": self.customer.id})
        report = self.env[MODEL_TEST_REPORT].create(
            {
                "request_id": request.id,
                "language": "bilingual",
                "recipient_id": self.customer.partner_id.id,
                "delivery_note": "123 Nguyen Trai, HCMC",
            }
        )

        messages = self.env[MODEL_MAIL_MESSAGE]
        with patch.object(type(messages), "raise_event", autospec=True) as raised:
            report._create_posting_task()

        notices = [call for call in raised.call_args_list if call.args[1] == EVENT_TEST_REPORT_TO_POST]
        self.assertEqual(len(notices), 1)
        self.assertIn(self.delivery_person.user_id.partner_id, notices[0].kwargs["partners"])
