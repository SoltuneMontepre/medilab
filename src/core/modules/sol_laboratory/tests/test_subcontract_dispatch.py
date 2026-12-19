from ast import literal_eval

from freezegun import freeze_time

from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tests import tagged

from .dispatch_case import DispatchCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import MODEL_SUBCONTRACT_DISPATCH, MODEL_TEST_RESULT
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestSubcontractDispatch(DispatchCase):
    def test_accepting_a_suggestion_outsources_the_test_into_the_subcontractor_draft_dispatch(self):
        other = self.add_test()
        self.test.outsourcing_suggested = True

        dispatch = self.outsource()

        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(self.test.parameter_method_id, self.northern_way)
        self.assertFalse(self.test.outsourcing_suggested)
        self.assertEqual(self.sample.status, "testing")
        self.assertEqual(dispatch.status, "draft")
        self.assertEqual(dispatch.subcontractor_id, self.northern)
        self.assertEqual(dispatch.sample_test_ids, self.test)
        other_way = self.northern_way.copy({"parameter_id": other.parameter_id.id})
        self.offer(other.parameter_id, self.sample_type, other_way)
        other.invalidate_recordset(["subcontracted_method_ids", "outsourcing_method_ids"])
        # The department's plan finds a slot for it in-house, so the suggestion is set here.
        other.outsourcing_suggested = True
        self.assertEqual(self.outsource(other, other_way), dispatch)
        self.assertEqual(dispatch.sample_test_ids, self.test | other)

    def test_an_archived_subcontractor_cannot_be_chosen(self):
        self.archive_in_use(self.coastal)
        self.test.invalidate_recordset(["subcontracted_method_ids"])

        self.assertNotIn(self.coastal_way, self.test.subcontracted_method_ids)
        with self.assertRaises(UserError):
            self.outsource(way=self.coastal_way)
        with self.assertRaises(ValidationError):
            self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.head).create(
                {"subcontractor_id": self.coastal.id}
            )

    def test_a_dispatch_records_its_delivery_service_with_the_tracking_number(self):
        dispatch = self.as_person(self.outsource(), self.head)
        dispatch.expected_date = "2026-10-16"

        with self.assertRaises(UserError):
            dispatch.action_send()
        dispatch.write({"courier_id": self.courier.id, "delivery_service": "Viettel Post"})
        with self.assertRaisesRegex(UserError, "tracking number"):
            dispatch.action_send()
        dispatch.tracking_number = "VTP 8402 1157 2210"
        dispatch.action_send()

        self.assertEqual(dispatch.status, "sent")
        self.assertEqual(str(dispatch.sent_date), "2026-10-12")

    def test_a_dispatch_moves_only_by_its_buttons_and_is_not_cancelled_once_results_exist(self):
        dispatch = self.send_dispatch(self.outsource())
        with self.assertRaises(UserError):
            dispatch.write({"status": "draft"})
        dispatch.action_receive()

        self.enter()
        with self.assertRaises(UserError):
            dispatch.action_cancel()
        self.assertEqual(dispatch.status, "received")

    def test_a_sent_dispatch_appears_on_the_outsourcing_schedule_with_its_expected_date(self):
        dispatch = self.outsource()
        schedule = literal_eval(
            assert_instance(self.env.ref("sol_laboratory.action_medilab_subcontract_dispatch_schedule").domain, str)
        )
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH]
        self.assertNotIn(dispatch, dispatches.search(schedule))

        self.send_dispatch(dispatch)

        self.assertIn(dispatch, dispatches.search(schedule))
        self.assertEqual(str(dispatch.expected_date), "2026-10-16")

    def test_sample_delivery_staff_see_the_dispatches_they_carry_with_the_subcontractor_and_date_sent(self):
        dispatch = self.send_dispatch(self.outsource())

        to_carry = literal_eval(
            assert_instance(self.env.ref("sol_laboratory.action_medilab_subcontract_dispatch_carry").domain, str)
        )
        carried = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.courier).search(to_carry)

        self.assertEqual(carried, dispatch)
        self.assertEqual(carried.subcontractor_id, self.northern)
        self.assertEqual(str(carried.sent_date), "2026-10-12")
        self.assertFalse(self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.chemist).search([]))

    def test_a_subcontractor_user_sees_the_sent_dispatches_of_their_own_subcontractor_only(self):
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH]
        northern = self.outsource()
        self.assertFalse(dispatches._portal_dispatches(self.northern_user))
        self.send_dispatch(northern)
        other = self.add_test()
        other.outsourcing_suggested = True
        southern_way = self.southern_way.copy({"parameter_id": other.parameter_id.id})
        self.offer(other.parameter_id, self.sample_type, southern_way)

        southern = self.send_dispatch(self.outsource(other, southern_way))

        self.assertEqual(dispatches._portal_dispatches(self.northern_user), northern)
        self.assertEqual(dispatches._portal_dispatches(self.southern_user), southern)

    def test_a_subcontractor_result_records_its_user_and_waits_for_approval_like_any_other(self):
        self.department.manager_id = self.head.employee_id
        self.head.user_id.notification_type = "inbox"
        dispatch = self.receive_dispatch(self.outsource())
        portal = self.env[MODEL_SUBCONTRACT_DISPATCH]

        result = portal._portal_dispatches(self.northern_user)._portal_enter_result(self.test.id, "0,008", "")

        self.assertEqual(result.entered_by_id, self.northern_user)
        self.assertEqual(result.value, 0.008)
        self.assertEqual(result.status, "requested")
        self.assertFalse(result.machine_id)
        self.assertEqual(self.test.status, "result_entered")
        sent_notice = self.env["mail.message"].search(
            [
                ("model", "=", result._name),
                ("res_id", "=", result.id),
                ("subtype_id", "=", self.env.ref("sol_laboratory.event_test_result_sent").id),
            ]
        )
        self.assertEqual(sent_notice.notification_ids.res_partner_id, self.head.user_id.partner_id)
        with self.assertRaisesRegex(UserError, r"already entered"):
            dispatch._portal_enter_result(self.test.id, "0.009", "")
        self.assertFalse(self.as_person(result, self.tester).approval_can_sign)
        with self.assertRaises(UserError):
            self.send(result)
        with self.assertRaises(UserError):
            self.as_person(result, self.tester).conclusion = "pass"
        with self.assertRaises(UserError):
            self.as_person(result, self.head).value = 0.007
        with self.assertRaisesRegex(UserError, r"Assess the result against the regulation"):
            self.approve(result)
        self.assertFalse(self.as_person(result, self.head)._mobile_actions()["sign"])
        self.as_person(result, self.head).conclusion = "pass"
        self.assertTrue(self.as_person(result, self.head)._mobile_actions()["sign"])
        self.approve(result)
        self.assertEqual(result.status, "approved")
        self.assertEqual(self.test.status, "approved")

    def test_an_out_of_limit_subcontractor_result_keeps_its_warning_and_passes_only_with_a_reason(self):
        dispatch = self.receive_dispatch(self.outsource())

        result = self.enter_on_portal(dispatch, "4.6")

        self.assertEqual(result.status, "requested")
        self.assertIn("above the regulation limit", result.check_warning or "")
        self.assertEqual(result.system_assessment, "fail")
        self.as_person(result, self.head).conclusion = "pass"
        with self.assertRaisesRegex(UserError, r"assessed 4.6 mg/g as Fail; give the reason"):
            self.approve(result)
        self.as_person(result, self.head).conclusion = "fail"
        self.approve(result)
        self.assertEqual(result.status, "approved")

    def test_a_tester_enters_an_outsourced_result_only_once_the_dispatch_is_received(self):
        dispatch = self.outsource()
        with self.assertRaises(UserError):
            self.enter()

        self.receive_dispatch(dispatch)
        result = self.enter()

        self.assertEqual(result.entered_by_id, self.tester.user_id)
        with self.assertRaises(UserError):
            result.machine_id = self.fast

    def test_a_rejected_outsourced_result_sends_the_test_back_to_its_subcontractor(self):
        self.receive_dispatch(self.outsource())
        result = self.enter()
        self.send(result)

        self.as_person(result, self.head).action_reject("The subcontractor's report shows another sample.")

        self.assertEqual(self.test.status, "outsourced")
        retest = (
            self.env[MODEL_TEST_RESULT]
            .with_user(self.northern_user)
            .sudo()
            .create({"sample_test_id": self.test.id, "value": 0.006})
        )
        self.assertTrue(retest.is_reported)
        self.assertEqual(result.status, "rejected")

    def test_a_test_joins_a_dispatch_only_through_the_dispatch(self):
        dispatch = self.outsource()
        in_house = self.add_test()

        with self.assertRaises(UserError):
            self.as_person(in_house, self.head).write({"dispatch_ids": [Command.link(persisted_id(dispatch))]})
        with self.assertRaises(ValidationError):
            self.as_person(self.test, self.head).write({"parameter_method_id": self.southern_way.id})
        self.assertEqual(dispatch.sample_test_ids, self.test)
        self.assertEqual(self.test.subcontractor_id, self.northern)
