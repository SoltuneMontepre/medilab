from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import tagged

from .change_request_case import ChangeRequestCase
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_CHANGE_REQUEST,
    MODEL_CHANGE_REQUEST_CORRECTOR,
    MODEL_CHANGE_REQUEST_RAISE,
    MODEL_TEST_REPORT,
    MODEL_TEST_RESULT,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id


@tagged("post_install", "-at_install")
class TestChangeRequestRaise(ChangeRequestCase):
    """On a change request for an issued report, a person who may edit results ticks the results to correct in a table
    and may say what to change in each; each becomes a change request of its own that joins the report's. Other people
    ask for a change of the report itself."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.arsenic_test = cls.add_test()

    def issued_report(self):
        """The report of the lead and arsenic results, signed and issued."""
        self.complete()
        self.complete(test=self.arsenic_test)
        report = self.report()
        self.sign(report)
        return report

    def open_dialog(self, document, person):
        return (
            self.env[MODEL_CHANGE_REQUEST_RAISE]
            .with_user(person.user_id)
            .with_context(default_document_model=document._name, default_document_id=document.id)
            .create({"requested_change": "Correct the value.", "reason": "The dilution was 4."})
        )

    def test_the_report_lists_its_results_and_raise_waits_for_a_ticked_one(self):
        report = self.issued_report()
        dialog = self.open_dialog(report, self.tester)

        self.assertEqual(dialog.document_name, report.display_name)
        self.assertEqual(dialog.line_ids.result_id, report.result_ids)
        lead = dialog.line_ids.filtered(lambda line: line.result_id.sample_test_id == self.test)
        self.assertEqual(
            (lead.sample_code, lead.parameter_name, lead.value_text),
            (self.sample.code, self.parameter.name, lead.result_id.measurement_display),
        )
        self.assertFalse(dialog.can_raise)
        with self.assertRaisesRegex(UserError, "Choose the results to correct"):
            dialog.action_raise()

        action = dialog.action_select_all()
        self.assertEqual((action["res_model"], action["res_id"]), (MODEL_CHANGE_REQUEST_RAISE, dialog.id))
        self.assertEqual(dialog.line_ids.mapped("selected"), [True, True])
        self.assertTrue(dialog.can_raise)
        dialog.action_clear()
        self.assertEqual(dialog.line_ids.mapped("selected"), [False, False])
        self.assertFalse(dialog.can_raise)

    def test_each_ticked_result_gets_its_own_change_request_joining_the_reports(self):
        report = self.issued_report()
        dialog = self.open_dialog(report, self.tester)
        dialog.action_select_all()
        lead = dialog.line_ids.filtered(lambda line: line.result_id.sample_test_id == self.test)
        lead.change = "Change the lead value to 0.006."

        dialog.action_raise()

        requests = self.env[MODEL_CHANGE_REQUEST].search(
            [("document_model", "=", MODEL_TEST_RESULT), ("document_id", "in", report.result_ids.ids)]
        )
        self.assertCountEqual(requests.mapped("document_id"), report.result_ids.ids)
        change_of = {request.document_id: request.requested_change for request in requests}
        self.assertEqual(change_of[persisted_id(lead.result_id)], "Change the lead value to 0.006.")
        self.assertEqual(change_of[persisted_id(report.result_ids - lead.result_id)], "Correct the value.")
        self.assertEqual(set(requests.mapped("reason")), {"The dilution was 4."})
        joined = requests.report_change_request_id
        self.assertEqual((joined.document_model, joined.document_id), (MODEL_TEST_REPORT, report.id))

    def test_each_ticked_result_is_corrected_by_the_person_chosen_on_its_line(self):
        report = self.issued_report()
        dialog = self.open_dialog(report, self.tester)
        self.assertEqual(dialog.line_ids.corrector_id, self.tester)
        dialog.action_select_all()
        lead = dialog.line_ids.filtered(lambda line: line.result_id.sample_test_id == self.test)
        lead.corrector_choice_id = (
            self.env[MODEL_CHANGE_REQUEST_CORRECTOR]
            .with_user(self.tester.user_id)
            .search([("person_id", "=", self.other_tester.id)])
        )

        dialog.action_raise()

        requests = self.env[MODEL_CHANGE_REQUEST].search(
            [("document_model", "=", MODEL_TEST_RESULT), ("document_id", "in", report.result_ids.ids)]
        )
        corrector_of = {request.document_id: request.corrector_id for request in requests}
        self.assertEqual(corrector_of[persisted_id(lead.result_id)], self.other_tester)
        self.assertEqual(corrector_of[persisted_id(report.result_ids - lead.result_id)], self.tester)

    def test_a_person_who_does_not_edit_results_asks_for_a_change_of_the_report_itself(self):
        report = self.issued_report()
        dialog = self.open_dialog(report, self.courier)
        self.assertTrue(dialog.can_raise)

        action = dialog.action_raise()

        request = self.env[MODEL_CHANGE_REQUEST].browse(action["res_id"])
        self.assertEqual((request.document_model, request.document_id), (MODEL_TEST_REPORT, report.id))
        self.assertEqual((request.requested_by_id, request.requested_change), (self.courier, "Correct the value."))

    def test_a_result_is_raised_on_directly_without_a_table(self):
        result = self.complete()
        dialog = self.open_dialog(result, self.tester)
        self.assertFalse(dialog.line_ids)
        self.assertTrue(dialog.can_raise)

        action = dialog.action_raise()

        request = self.env[MODEL_CHANGE_REQUEST].browse(action["res_id"])
        self.assertEqual((request.document_model, request.document_id), (MODEL_TEST_RESULT, result.id))

    def test_the_corrector_list_of_a_result_is_filtered_by_a_plain_link_to_the_result(self):
        result = self.complete()
        dialog = self.open_dialog(result, self.tester)
        arch = etree.fromstring(dialog.get_view()["arch"])
        # The web client sends a many2one reference as an object, so the list cannot be filtered by the document.
        field = arch.find("group/field[@name='corrector_choice_id']")
        self.assertIsNotNone(field)
        domain = field.get("domain") if field is not None else None

        self.assertEqual(dialog.result_id, result)
        self.assertEqual(domain, "[('result_id', '=', result_id)]")
        offered = dialog.env[MODEL_CHANGE_REQUEST_CORRECTOR].name_search(
            domain=[("result_id", "=", dialog.result_id.id)]
        )
        self.assertIn(dialog.corrector_choice_id.id, [choice_id for choice_id, _name in offered])
