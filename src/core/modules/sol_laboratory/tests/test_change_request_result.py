from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CHANGE_REQUEST_CORRECTOR,
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_DEPARTMENT,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PERSON,
    MODEL_TEST_RESULT,
)


@tagged("post_install", "-at_install")
class TestChangeRequestResult(ChangeRequestCase):
    def test_an_approved_change_request_creates_a_new_version_linked_to_the_old_one(self):
        result = self.complete(value_decimals=4)
        request = self.raise_on(result)
        self.limit.max_value = 0.02

        self.sign(request)

        version = self.env[MODEL_TEST_RESULT].browse(request.new_document_id)
        self.assertEqual(request.status, "applied")
        self.assertEqual((version.version, version.replaces_id, version.status), (2, result, "none"))
        self.assertTrue(version.is_reported)
        # The new version keeps the measurement, its decimals and the limit copied with the old one.
        self.assertEqual((version.value, version.value_decimals), (0.008, 4))
        self.assertEqual((version.limit_max, version.unit_id), (0.01, result.unit_id))
        self.assertTrue(result.is_replaced)
        self.assertEqual(self.as_person(result, self.tester).status, "approved")
        self.assertEqual(self.test.status, "testing")
        self.assertEqual(self.test._testing_task().note, request.requested_change)
        message = self.messages(request)
        self.assertEqual(message.subtype_id, self.env.ref("sol_laboratory.event_change_request_approved"))
        self.assertEqual(message.notification_ids.res_partner_id, self.tester.user_id.partner_id)

    def test_an_approved_correction_goes_to_the_tester_who_held_the_test(self):
        result = self.complete()
        request = self.raise_on(result)

        self.assertEqual(request.corrector_id, self.tester)
        self.sign(request)

        task = self.test._testing_task()
        self.assertEqual((task.assignee_id, task.status), (self.tester, "assigned"))
        self.assertEqual(task.assigned_by_id, self.tester)

    def test_the_person_raising_a_correction_chooses_who_corrects_it(self):
        result = self.complete()
        wizard = (
            self.env[MODEL_CHANGE_REQUEST_RAISE]
            .with_user(self.tester.user_id)
            .with_context(default_document_model=result._name, default_document_id=result.id)
            .create({"requested_change": "Change the lead value to 0.006.", "reason": "The dilution was 4."})
        )
        self.assertEqual(wizard.corrector_id, self.tester)
        wizard.corrector_choice_id = self.choice_of(self.other_tester, self.tester)

        request = self.env[MODEL_CHANGE_REQUEST].browse(wizard.action_raise()["res_id"])
        self.sign(request)

        task = self.test._testing_task()
        self.assertEqual((task.assignee_id, task.status), (self.other_tester, "assigned"))
        version = self.env[MODEL_TEST_RESULT].browse(request.new_document_id)
        self.assertEqual(version.entered_by_id, self.other_tester.user_id)

    def test_a_tester_who_may_not_read_people_chooses_the_corrector_among_those_who_may_correct(self):
        result = self.complete()
        self.open_dialog(result, self.other_tester)
        wizard = self.open_dialog(result, self.tester)
        with self.assertRaises(AccessError):
            self.env[MODEL_PERSON].with_user(self.tester.user_id).name_search("")

        offered = (
            self.env[MODEL_CHANGE_REQUEST_CORRECTOR]
            .with_user(self.tester.user_id)
            .name_search("", [("result_id", "=", result.id)])
        )

        self.assertCountEqual([name for _id, name in offered], self.correctors().mapped("name"))
        self.assertEqual(wizard.corrector_choice_id.person_id, self.tester)

    def test_only_people_authorized_for_the_parameter_are_offered_and_accepted_as_corrector(self):
        result = self.complete()
        unauthorized = self.create_person("Ta Van Khai", self.department, login="ta.van.khai")

        self.open_dialog(result, self.tester)

        offered = self.env[MODEL_CHANGE_REQUEST_CORRECTOR].with_user(self.tester.user_id).search([])
        self.assertNotIn(unauthorized, offered.person_id)
        self.assertIn(self.other_tester, offered.person_id)
        with self.assertRaises(UserError):
            self.env[MODEL_CHANGE_REQUEST].with_user(self.tester.user_id)._raise(
                result._name,
                result.id,
                "Change the lead value to 0.006.",
                "The dilution was 4.",
                corrector=unauthorized,
            )

    def correctors(self):
        """The people of the department testing the lead result who are authorized to test lead."""
        authorizations = self.env[MODEL_PARAMETER_AUTHORIZATION]
        people = self.env[MODEL_PERSON].search([("department_id", "=", self.department.id)])
        return people.filtered(lambda person: authorizations._authorized(person, self.parameter))

    def open_dialog(self, result, person):
        return (
            self.env[MODEL_CHANGE_REQUEST_RAISE]
            .with_user(person.user_id)
            .with_context(default_document_model=result._name, default_document_id=result.id)
            .create({"requested_change": "Change the lead value to 0.006.", "reason": "The dilution was 4."})
        )

    def choice_of(self, person, chooser):
        """The choice of the person the chooser sees in the Corrector field."""
        return (
            self.env[MODEL_CHANGE_REQUEST_CORRECTOR].with_user(chooser.user_id).search([("person_id", "=", person.id)])
        )

    def test_a_correction_is_assigned_only_within_the_department_testing_the_result(self):
        result = self.complete()
        outsider = self.create_person("Vo Van Phuc", self.env[MODEL_DEPARTMENT].create({"name": "Microbiology"}))

        with self.assertRaises(UserError):
            self.env[MODEL_CHANGE_REQUEST].with_user(self.tester.user_id)._raise(
                result._name, result.id, "Change the lead value to 0.006.", "The dilution was 4.", corrector=outsider
            )

    def test_a_correction_nobody_held_waits_in_the_department_queue(self):
        result = self.complete()
        held = self.test._latest_testing_task()
        self.env.cr.execute("UPDATE medilab_task SET assignee_id = NULL WHERE id = %s", [held.id])
        held.invalidate_recordset(["assignee_id"])
        request = self.raise_on(result)

        self.assertFalse(request.corrector_id)
        self.sign(request)

        task = self.test._testing_task()
        self.assertEqual(
            (task.assignee_id, task.status, task.department_id), (self.env[MODEL_PERSON], "open", self.department)
        )

    def test_a_corrected_version_is_entered_by_whoever_takes_its_testing_task(self):
        result = self.complete()
        held = self.test._latest_testing_task()
        self.env.cr.execute("UPDATE medilab_task SET assignee_id = NULL WHERE id = %s", [held.id])
        held.invalidate_recordset(["assignee_id"])
        request = self.raise_on(result)
        self.sign(request)
        version = self.env[MODEL_TEST_RESULT].browse(request.new_document_id)
        self.assertEqual(version.entered_by_id, result.entered_by_id)

        self.test._testing_task().with_user(self.other_tester.user_id).action_claim()

        self.assertEqual(version.entered_by_id, self.other_tester.user_id)
        self.assertEqual(result.entered_by_id, self.tester.user_id)

    def test_a_result_nobody_held_still_offers_everyone_who_may_correct_it(self):
        result = self.complete()
        held = self.test._latest_testing_task()
        self.env.cr.execute("UPDATE medilab_task SET assignee_id = NULL WHERE id = %s", [held.id])
        held.invalidate_recordset(["assignee_id"])

        wizard = self.open_dialog(result, self.tester)

        self.assertFalse(wizard.corrector_choice_id)
        offered = self.env[MODEL_CHANGE_REQUEST_CORRECTOR].with_user(self.tester.user_id).search([])
        self.assertEqual(offered.person_id, self.correctors())

    def test_the_new_version_is_signed_again_and_reported_in_place_of_the_old_one(self):
        result = self.complete()
        request = self.raise_on(result)
        self.sign(request)
        version = self.env[MODEL_TEST_RESULT].browse(request.new_document_id)

        self.as_person(version, self.tester).write({"value": 0.006, "conclusion": "pass"})
        self.send(version)
        self.approve(version)

        self.assertEqual((version.status, self.test.status, self.request.status), ("approved", "approved", "completed"))
        self.assertEqual(self.report().result_ids, version)

    def test_an_issued_report_keeps_showing_the_results_its_pdf_prints(self):
        result = self.complete()
        report = self.report()
        self.assertEqual(report.printed_result_ids, result)
        self.sign(report)
        request = self.raise_on(result)

        self.sign(request)

        version = self.env[MODEL_TEST_RESULT].browse(request.new_document_id)
        self.assertEqual(report.status, "issued")
        self.assertEqual(report.result_ids, version)
        self.assertEqual(report.printed_result_ids, result)
        self.assertEqual(report.printed_result_ids.value, 0.008)

    def test_a_rejected_correction_of_a_reported_result_takes_another_change_request(self):
        result = self.complete()
        self.sign(self.report())
        request = self.raise_on(result)
        self.sign(request)
        version = self.env[MODEL_TEST_RESULT].browse(request.new_document_id)
        self.send(version)
        self.as_person(version, self.head).action_reject("The worksheet still shows a dilution of 5.")
        with self.assertRaises(UserError):
            self.enter(value=0.006)
        self.assertFalse(self.test._testing_task())

        again = self.raise_on(version, reason="The digest was diluted 4 times.")
        self.sign(again)

        self.assertEqual(self.env[MODEL_TEST_RESULT].browse(again.new_document_id).version, 3)

    def test_a_rejected_change_request_leaves_the_result_untouched_and_records_the_reason(self):
        result = self.complete()
        request = self.raise_on(result)

        self.as_person(request, self.lab_head).action_reject("The worksheet confirms a dilution of 5.")

        self.assertEqual(request.status, "rejected")
        self.assertEqual(request.rejection_reason, "The worksheet confirms a dilution of 5.")
        self.assertEqual((result.status, result.is_replaced, self.test.status), ("approved", False, "approved"))
        self.assertFalse(self.env[MODEL_TEST_RESULT].search_count([("replaces_id", "=", result.id)]))
        message = self.messages(request)
        self.assertEqual(message.subtype_id, self.env.ref("sol_laboratory.event_change_request_rejected"))
        self.assertIn("The worksheet confirms a dilution of 5.", (message.body or ""))
        with self.assertRaises(UserError):
            self.as_person(request, self.lab_head).action_withdraw()

    def test_no_screen_or_api_changes_a_signed_result(self):
        result = self.complete()
        with self.assertRaises(UserError):
            self.as_person(result, self.tester).value = 0.006

        self.sign(self.raise_on(result))

        with self.assertRaises(UserError):
            self.as_person(result, self.tester).value = 0.006
        self.assertEqual(result.value, 0.008)
