from freezegun import freeze_time
from lxml import etree

from odoo import fields
from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from .laboratory_files_case import stored_content
from .laboratory_signing_case import MEMBER_PERMISSIONS, SIGNER_PERMISSIONS
from .result_case import ResultCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.approvals import DECISION_SIGNED, STATE_NONE
from odoo.addons.sol_laboratory.constants.laboratory_files import MEMBER_ROLE, RAW_DATA, SYNCED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_LABORATORY_FILE,
    MODEL_LABORATORY_FILE_VERSION,
    MODEL_SAMPLE_TEST,
    MODEL_SIGNATURE,
    MODEL_TEST_REPORT,
    MODEL_TESTING_METHOD,
    MODEL_TESTING_METHOD_STEP,
)
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

SENT_EVENT = "sol_laboratory.event_test_result_sent"
REASON = "Mẫu không đủ thể tích để phân tích chì."
STEP = {"sequence": 1, "duration_minutes": 10, "instruction": "Weigh the sample."}
ENTRY_REFUSAL = (
    "A result is entered only for a received sample while %s is waiting, assigned, in testing or outsourced."
)


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestUnitWf04(ResultCase):
    """The lead way of testing on bottled water reports in mg/L, and its regulation allows at most 0.010 mg/L. The head
    of the department is told of sent results and signs result-file versions of the sample's folders, which both
    testers are members of."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.unit.name = "mg/L"
        cls.limit.decimals = 3
        cls.department.manager_id = cls.head.employee_id
        cls.head.user_id.notification_type = "inbox"
        file_chain = cls.approval_chain(
            MODEL_LABORATORY_FILE_VERSION, (("Head of department", "qa_file_head", False, True),)
        )
        cls.head.role_ids |= file_chain.level_ids.role_id
        cls.grant(cls.head, *SIGNER_PERMISSIONS)
        for person in (cls.tester, cls.other_tester):
            cls.grant(person, *MEMBER_PERMISSIONS)
        folders = cls.sample._create_laboratory_folders(cls.head.user_id)
        cls.raw_data = folders.filtered(lambda folder: folder.category == RAW_DATA)
        cls.results = folders - cls.raw_data
        for folder in folders:
            folder.member_ids = [
                Command.create({"user_id": person.user_id.id, "role": MEMBER_ROLE})
                for person in (cls.tester, cls.other_tester)
            ]

    def refusal(self, call, *args):
        """The message of the UserError the call raises."""
        with self.assertRaises(UserError) as caught:
            call(*args)
        return caught.exception.args[0]

    def cancel(self, test, reason=REASON):
        self.as_person(test, self.head).action_cancel(reason)

    def test_wf04_tester_reads_but_cannot_edit_sample_request_type_or_regulation_in_the_form(self):
        sample = self.as_person(self.sample, self.tester)
        arch = etree.fromstring(sample.get_view(view_type="form")["arch"])

        for name in ("request_id", "sample_type_id", "regulation_id"):
            with self.subTest(field=name):
                (field,) = assert_instance(arch.xpath(f"//sheet/group/group/field[@name='{name}']"), list)
                self.assertEqual(field.get("readonly"), "1")

    def test_wf04_audit_names_the_result_and_shows_a_missing_measurement_as_blank(self):
        result = self.enter(value=0.5)
        entry = self.env[MODEL_AUDIT_ENTRY].create(
            {
                "source": "screen",
                "action": "edit",
                "document_model": result._name,
                "document_id": result.id,
                "change_ids": [Command.create({"field_name": "value", "old_value": "False", "new_value": "0.5"})],
            }
        )

        self.assertEqual(entry.document_name, result.display_name)
        self.assertEqual(entry.change_ids.display_name, "Value: — → 0.5")
        arch = etree.fromstring(entry.get_view(view_type="form")["arch"])
        self.assertTrue(arch.xpath("//field[@name='document_name']"))
        self.assertFalse(arch.xpath("//field[@name='document_id' or @name='document_model' or @name='parent_id']"))

    def cancel_test_shown(self, test):
        """Whether the head's sample test form shows Cancel Test for the test."""
        view = self.as_person(self.env[MODEL_SAMPLE_TEST], self.head).get_view(view_type="form")
        arch = etree.fromstring(view["arch"])
        (button,) = assert_instance(arch.xpath("//header/button[@string='Cancel Test']"), list)
        can_cancel = self.as_person(test, self.head).can_cancel
        return not safe_eval(button.get("invisible", "False"), {"can_cancel": can_cancel})

    def sent_messages(self, result):
        return self.env["mail.message"].search(
            [
                ("model", "=", result._name),
                ("res_id", "=", result.id),
                ("subtype_id", "=", self.env.ref(SENT_EVENT).id),
            ]
        )

    def signatures(self, record):
        return self.env[MODEL_SIGNATURE].search(
            [("document_model", "=", record._name), ("document_id", "=", record.id)], order="id"
        )

    def version_saved_by(self, person, folder=None, content="Pb 0.004 mg/L"):
        file = self.env[MODEL_LABORATORY_FILE]._get_or_create(folder or self.results, "ket-qua-pb.xlsx")
        return file._add_version(content=stored_content(self.env, content), source=SYNCED, user=person.user_id)

    def assert_version_refused(self, version, person, message):
        """The person may neither sign nor reject the version, signing it is refused with the message and it stays as
        it was."""
        as_person = self.as_person(version, person)
        self.assertFalse(as_person.approval_can_sign)
        self.assertFalse(as_person.approval_can_reject)
        self.assertEqual(self.refusal(as_person.action_sign), message)
        self.assertEqual((version.approval_state, version.document_version), (STATE_NONE, 1))
        self.assertFalse(self.signatures(version))

    def assert_sent_by_the_tester(self, value, warning):
        """The tester's passing result of the value, measured in its booking, is sent: it awaits approval signed by the
        tester, closes the testing task and tells the head, and keeps the warning it was sent with."""
        booking = self.schedule(self.test, self.tester)
        result = self.enter(value=value)

        self.send(result)

        self.assertEqual(result.status, "requested")
        signature = self.signatures(result)
        self.assertEqual((signature.signer_id, signature.decision), (self.tester, DECISION_SIGNED))
        self.assertEqual(self.test.status, "result_entered")
        self.assertEqual(self.task.status, "done")
        self.assertEqual(booking.status, "done")
        message = self.sent_messages(result)
        self.assertEqual(message.notification_ids.res_partner_id, self.head.user_id.partner_id)
        self.assertIn(f"Result {result._email_reference()} was sent for approval.", str(message.body))
        self.assertEqual(result.check_warning or False, warning)

    def test_wf04_01_a_value_equal_to_the_lod_suggests_the_below_loq_text_and_keeps_the_value(self):
        self.applicability.write({"lod": 0.005, "loq": 0.015})

        result = self.enter(value=0.005)

        self.assertEqual((result.status, result.is_reported), (STATE_NONE, True))
        self.assertEqual((result.unit_id.name, result.lod, result.loq), ("mg/L", 0.005, 0.015))
        self.assertEqual((result.limit_max_set, result.limit_max, result.limit_unit_id.name), (True, 0.01, "mg/L"))
        self.assertEqual(result.value_suggestion, "<0.015 mg/L (below LOQ)")
        self.as_person(result, self.tester).action_use_suggestion()
        self.assertEqual((result.value_text, result.value), ("<0.015 mg/L (below LOQ)", 0.005))

    def test_wf04_01_starting_the_testing_task_starts_its_booking_test_sample_and_request(self):
        booking = self.schedule(self.test, self.tester)
        self.assertEqual((booking.status, self.test.status), ("scheduled", "assigned"))

        self.as_person(self.task, self.tester).action_start()

        self.assertEqual((self.task.status, booking.status), ("in_progress", "in_progress"))
        self.assertEqual((self.test.status, self.sample.status, self.request.status), ("testing", "testing", "testing"))
        self.send(self.enter())
        self.assertEqual((self.sample.status, self.request.status), ("awaiting_approval", "awaiting_approval"))

    def test_wf04_01_a_head_not_assigned_the_testing_task_cannot_enter_its_result(self):
        self.assertFalse(self.as_person(self.test, self.head).can_enter_result)
        message = self.refusal(self.enter, self.head)

        self.assertEqual(message, f"Claim the testing task of {self.test.display_name} before entering its result.")
        self.assertFalse(self.test.result_ids)

    def test_wf04_01_no_result_is_entered_while_one_awaits_approval(self):
        sent = self.enter()
        self.send(sent)
        self.assertEqual(self.test.status, "result_entered")

        self.assertFalse(self.as_person(self.test, self.tester).can_enter_result)
        message = self.refusal(self.enter)

        self.assertEqual(message, ENTRY_REFUSAL % self.test.display_name)
        self.assertEqual(self.test.result_ids, sent)

    def test_wf04_01_no_result_is_entered_for_a_cancelled_sample_test(self):
        self.cancel(self.test)

        self.assertFalse(self.as_person(self.test, self.tester).can_enter_result)
        message = self.refusal(self.enter)

        self.assertEqual(message, ENTRY_REFUSAL % self.test.display_name)
        self.assertFalse(self.test.result_ids)

    def test_wf04_02_a_value_just_outside_the_margin_is_sent_without_a_warning(self):
        self.assert_sent_by_the_tester(0.0089, False)

    def test_wf04_02_a_value_exactly_on_the_margin_is_sent_and_keeps_its_warning(self):
        self.assert_sent_by_the_tester(0.009, "0.009 mg/L is within 10% of the regulation limit 0.010 mg/L.")

    def test_wf04_02_a_value_on_the_limit_is_sent_and_keeps_its_warning(self):
        self.assert_sent_by_the_tester(0.010, "0.010 mg/L is within 10% of the regulation limit 0.010 mg/L.")

    def test_wf04_02_a_result_without_a_value_is_refused_before_a_signing_code_is_asked(self):
        result = self.enter()
        result.sudo().write({"value": False, "value_text": False})

        message = self.refusal(self.as_person(result, self.tester).action_request_sign)

        self.assertEqual(message, "Enter the result as a number or as a text.")
        self.assertEqual(result.status, "none")

    def test_wf04_03_the_tester_cannot_withdraw_their_signature_of_an_approved_result(self):
        result = self.enter()
        self.send(result)
        self.approve(result)

        as_tester = self.as_person(result, self.tester)
        self.assertFalse(as_tester.approval_can_withdraw)
        message = self.refusal(as_tester.action_withdraw)

        self.assertEqual(message, "The process of the document is completed, so a signature cannot be withdrawn.")
        self.assertEqual((result.status, self.test.status), ("approved", "approved"))
        self.assertFalse(self.signatures(result).filtered("withdrawn_at"))

    def assert_cancelled(self, test, task):
        self.assertEqual(test.status, "cancelled")
        self.assertEqual((test.cancel_reason, test.cancelled_by_id), (REASON, self.head))
        self.assertEqual(test.cancelled_at, fields.Datetime.now())
        self.assertEqual(task.status, "cancelled")
        # A measurement already started keeps its place on the machine until its end.
        self.assertFalse(test.booking_ids._open().filtered(lambda booking: booking.status != "in_progress"))

    def assert_draft_report_leaves_out(self, test, approved):
        report = self.env[MODEL_TEST_REPORT].search([("request_id", "=", self.request.id)])
        self.assertEqual(report.status, "draft")
        self.assertEqual(report.result_ids, approved)
        self.assertNotIn(test, report.result_ids.sample_test_id)

    def approved_lead_and_arsenic(self):
        """The lead result approved, and an arsenic test assigned to the tester with a scheduled booking."""
        lead = self.enter()
        self.send(lead)
        self.approve(lead)
        arsenic = self.add_test()
        booking = self.schedule(arsenic, self.tester)
        self.assertEqual((arsenic.status, booking.status), ("assigned", "scheduled"))
        return lead, arsenic, booking

    def test_wf04_04_cancelling_an_assigned_test_completes_a_sample_whose_other_tests_are_approved(self):
        lead, arsenic, booking = self.approved_lead_and_arsenic()
        task = arsenic._testing_task()

        self.cancel(arsenic)

        self.assert_cancelled(arsenic, task)
        self.assertEqual(booking.status, "cancelled")
        self.assertEqual(self.sample.status, "completed")
        self.assert_draft_report_leaves_out(arsenic, lead)

    def test_wf04_04_cancelling_a_waiting_test_leaves_a_sample_with_a_test_not_approved_as_it_was(self):
        self.enter()
        arsenic = self.create_parameter("Arsenic (As)", self.group)
        self.offer(arsenic, self.sample_type)
        waiting = self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": arsenic.id})
        task = self.testing_task(waiting)
        self.assertEqual((waiting.status, task.status), ("waiting", "open"))
        status = self.sample.status

        self.cancel(waiting)

        self.assert_cancelled(waiting, task)
        self.assertEqual(self.sample.status, status)
        self.assertEqual(self.test.status, "testing")

    def test_wf04_04_cancelling_a_test_in_testing_completes_a_sample_whose_other_tests_are_approved(self):
        lead, arsenic, booking = self.approved_lead_and_arsenic()
        self.as_person(booking, self.tester).action_start()
        self.assertEqual((arsenic.status, booking.status), ("testing", "in_progress"))
        task = arsenic._testing_task()

        self.cancel(arsenic)

        self.assert_cancelled(arsenic, task)
        self.assertEqual(booking.status, "in_progress")
        self.assertEqual(self.sample.status, "completed")
        self.assert_draft_report_leaves_out(arsenic, lead)

    def test_wf04_04_cancelling_without_a_reason_is_refused(self):
        message = self.refusal(self.cancel, self.test, "")

        self.assertEqual(message, "Give a reason for cancelling the test.")
        self.assertEqual((self.test.status, self.test.cancel_reason), ("assigned", False))
        self.assertEqual(self.task.status, "assigned")

    def test_wf04_04_a_test_whose_result_awaits_approval_cannot_be_cancelled(self):
        self.send(self.enter())
        self.assertEqual(self.test.status, "result_entered")

        self.assertFalse(self.cancel_test_shown(self.test))
        message = self.refusal(self.cancel, self.test)

        self.assertEqual(
            message, f"Only a waiting, assigned or testing sample test can be cancelled: {self.test.display_name}"
        )
        self.assertEqual((self.test.status, self.test.cancel_reason), ("result_entered", False))

    def test_wf04_05_a_version_of_a_raw_data_folder_file_is_not_signed(self):
        version = self.version_saved_by(self.tester, self.raw_data)

        self.assert_version_refused(version, self.head, "Only versions of the files of a result folder are signed.")

    def test_wf04_05_a_head_who_saved_the_version_cannot_sign_it(self):
        version = self.version_saved_by(self.head)

        as_head = self.as_person(version, self.head)
        self.assertFalse(as_head.approval_can_sign)
        self.assertEqual(self.refusal(as_head.action_sign), "You saved this version, so another person must sign it.")
        self.assertEqual((version.approval_state, version.document_version), (STATE_NONE, 1))
        self.assertFalse(self.signatures(version))
        self.assertTrue(as_head.approval_can_reject, "The person who saved a version may reject it.")

    def test_wf04_05_the_tester_who_saved_the_version_cannot_sign_it(self):
        version = self.version_saved_by(self.tester)

        self.assert_version_refused(version, self.tester, "You saved this version, so another person must sign it.")

    def test_wf04_05_a_member_without_the_head_role_cannot_sign_a_version(self):
        version = self.version_saved_by(self.tester)

        self.assert_version_refused(
            version,
            self.other_tester,
            "Only people with the role Head of department, or the role of a later level, can act at this level.",
        )

    def test_wf04_06_a_step_takes_the_number_after_a_used_one_and_a_number_used_on_another_method(self):
        steps = self.env[MODEL_TESTING_METHOD_STEP]
        spare = self.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 9997:2026", "name": "Spare method", "field_id": self.testing_field.id}
        )
        first = steps.create({**STEP, "method_id": self.method.id})

        after_it = steps.create({**STEP, "method_id": self.method.id, "sequence": 2})
        on_the_spare = steps.create({**STEP, "method_id": spare.id})
        self.env.flush_all()

        self.assertEqual(self.method.step_ids, first | after_it)
        self.assertEqual(self.method.step_ids.mapped("sequence"), [1, 2])
        self.assertEqual((spare.step_ids, on_the_spare.sequence), (on_the_spare, 1))
