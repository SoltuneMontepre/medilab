import re
from ast import literal_eval

from freezegun import freeze_time
from lxml import etree

from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from .dispatch_case import DispatchCase
from .scheduling_case import MONDAY
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE_BOOKING,
    MODEL_MAIL_MESSAGE,
    MODEL_PARAMETER_METHOD,
    MODEL_SAMPLE_TEST,
    MODEL_SAMPLE_TEST_OUTSOURCE,
    MODEL_SUBCONTRACT_DISPATCH,
    MODEL_SUBCONTRACT_DISPATCH_FAILURE,
    MODEL_SUBCONTRACT_DISPATCH_HANDOVER,
    MODEL_SUBCONTRACTOR,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

REASON = "The AAS is under repair and the customer needs the lead result before an inspection."
FAILURE = "The cold box lost its cooling on the way; the samples came back to the laboratory."
SENT_EVENT = "sol_laboratory.event_test_result_sent"
# Monday 12 October 2026 plus the three days Northern takes to send results back, the same in working days.
NORTHERN_EXPECTED = "2026-10-15"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestUnitWf05(DispatchCase):
    """The decision tables of WF-05 Outsourced testing: the head of the lead test's department outsources it, Vo Thi
    Giang carries the dispatch to Northern, which takes three days to send results back, and a lab QA enters its
    result. Microbiology has a head of its own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.department.manager_id = cls.head.employee_id
        cls.microbiology.manager_id = cls.microbiologist.employee_id
        (cls.head.user_id | cls.microbiologist.user_id).notification_type = "inbox"
        cls.northern_way.turnaround_days = 3

    def wizard(self, test, way, reason: str | bool = False, person=None):
        return self.as_person(self.env[MODEL_SAMPLE_TEST_OUTSOURCE], person or self.head).create(
            {"sample_test_id": test.id, "parameter_method_id": way.id, "reason": reason}
        )

    def suggestions(self):
        domain = assert_instance(self.env.ref("sol_laboratory.action_medilab_sample_test_outsourcing").domain, str)
        return self.env[MODEL_SAMPLE_TEST].search(literal_eval(domain))

    def listed(self, action, person=None):
        domain = assert_instance(self.env.ref(f"sol_laboratory.{action}")["domain"], str)
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH]
        return (self.as_person(dispatches, person) if person else dispatches).search(literal_eval(domain))

    def offered(self, record, person, label):
        """Whether the form of the record shows the person the header button with the label."""
        record = self.as_person(record, person)
        arch = record.get_views([(False, "form")])["views"]["form"]["arch"]
        buttons = assert_instance(etree.fromstring(arch).xpath("//header/button[@string=$label]", label=label), list)
        if not buttons:
            return False
        invisible = buttons[0].get("invisible")
        if not invisible:
            return True
        names = set(re.findall(r"[a-z_]+", invisible)) & set(record._fields)
        return not safe_eval(invisible, {name: record[name] for name in names})

    def lead_test(self, assignee=None, accepted=None, suggested=False):
        """Another lead test on the sample, accepted on the way when one is given, assigned to the person or waiting
        in the department queue."""
        accepted_values = {"parameter_method_id": accepted.id, "accepted_method_id": accepted.id} if accepted else {}
        test = self.env[MODEL_SAMPLE_TEST].create(
            {"sample_id": self.sample.id, "parameter_id": self.parameter.id, **accepted_values}
        )
        self.testing_task(test, assignee)
        test.outsourcing_suggested = suggested
        return test

    def icp_northern(self):
        """ICP-MS, another method for lead, tested by Northern."""
        icp = self.env[MODEL_TESTING_METHOD].create(
            {"code": "TCVN 10643:2014", "name": "Lead by ICP-MS", "field_id": self.testing_field.id}
        )
        way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": icp.id, "subcontractor_id": self.northern.id}
        )
        self.offer(self.parameter, self.sample_type, way)
        return way

    def arsenic_for_northern(self, turnaround=1, department=None):
        """An arsenic test on the sample, tested in-house by the department, outsourced to Northern into its draft
        dispatch; the lead test stays suggested for outsourcing."""
        arsenic = self.create_parameter("Arsenic (As)", self.group)
        in_house = self.env[MODEL_PARAMETER_METHOD].create(
            {
                "parameter_id": arsenic.id,
                "method_id": self.method.id,
                "department_id": (department or self.department).id,
            }
        )
        self.offer(arsenic, self.sample_type, in_house)
        way = self.northern_way.copy({"parameter_id": arsenic.id, "turnaround_days": turnaround})
        self.offer(arsenic, self.sample_type, way)
        test = self.env[MODEL_SAMPLE_TEST].create({"sample_id": self.sample.id, "parameter_id": arsenic.id})
        self.testing_task(test, self.tester if not department else None, department)
        test.outsourcing_suggested = True
        self.outsource(test, way)
        self.test.outsourcing_suggested = True
        return test

    def assert_outsourcing_refused(self, wizard, test, message):
        before = (test.status, test.parameter_method_id, test.dispatch_ids, test.emergency_outsource_reason)
        dispatches = self.env[MODEL_SUBCONTRACT_DISPATCH].search_count([])

        with self.assertRaises(UserError) as refusal:
            wizard.action_outsource()

        self.assertEqual(refusal.exception.args[0], message)
        test.invalidate_recordset()
        self.assertEqual(
            (test.status, test.parameter_method_id, test.dispatch_ids, test.emergency_outsource_reason), before
        )
        self.assertEqual(self.env[MODEL_SUBCONTRACT_DISPATCH].search_count([]), dispatches)

    def assert_opens(self, action, dispatch):
        self.assertEqual(action["res_model"], MODEL_SUBCONTRACT_DISPATCH)
        self.assertEqual(action["res_id"], dispatch.id)
        self.assertEqual(action["views"], [(False, "form")])

    def draft(self):
        dispatch = self.as_person(self.outsource(), self.head)
        dispatch.courier_id = self.courier
        return dispatch

    def assert_send_refused(self, dispatch, message):
        with self.assertRaises(UserError) as refusal:
            dispatch.action_send()

        self.assertEqual(refusal.exception.args[0], message)
        self.assertEqual(dispatch.status, "draft")
        self.assertFalse(dispatch.sent_date)

    def assert_listed_as_sent(self, dispatch):
        self.assertIn(dispatch, self.listed("action_medilab_subcontract_dispatch_schedule"))
        carried = self.listed("action_medilab_subcontract_dispatch_carry", self.courier)
        self.assertIn(dispatch, carried)
        self.assertEqual(str(carried.filtered(lambda other: other.id == dispatch.id).sent_date), "2026-10-12")

    def new_dispatch_with(self, test):
        return self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.head).create(
            {"subcontractor_id": self.northern.id, "sample_test_ids": [Command.link(persisted_id(test))]}
        )

    def failure_messages(self, dispatch):
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("notification_key", "=", f"subcontract_dispatch:{dispatch.id}:delivery_failed")]
        )

    def sent_messages(self, result):
        return self.env[MODEL_MAIL_MESSAGE].search(
            [("model", "=", result._name), ("res_id", "=", result.id), ("subtype_id", "=", self.env.ref(SENT_EVENT).id)]
        )

    def received_dispatch(self):
        return self.receive_dispatch(self.draft())

    def assert_no_result_entry(self, message):
        self.assertFalse(self.as_person(self.test, self.tester).can_enter_result)
        self.assertFalse(self.offered(self.test, self.tester, "Enter Result"))
        with self.assertRaises(UserError) as refusal:
            self.enter()
        self.assertEqual(refusal.exception.args[0], message)

    # UT-WF05-01 Outsource a sample test

    def test_accepting_a_suggestion_releases_the_bookings_and_lists_the_test_in_the_draft_dispatch(self):
        booking = self.schedule(self.test, self.tester)
        self.test.outsourcing_suggested = True
        self.assertIn(self.test, self.suggestions())

        action = self.wizard(self.test, self.northern_way).action_outsource()

        dispatch = self.test.dispatch_ids
        self.assert_opens(action, dispatch)
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(self.test.parameter_method_id, self.northern_way)
        self.assertEqual((dispatch.subcontractor_id, dispatch.status), (self.northern, "draft"))
        self.assertEqual(self.task.status, "cancelled")
        self.assertEqual(booking.status, "cancelled")
        self.assertFalse(self.test.booking_ids._open())
        self.assertIn(self.test, dispatch.sample_test_ids)
        self.assertNotIn(self.test, self.suggestions())

    def test_a_waiting_test_outsourced_straight_away_shows_its_reason_and_leaves_its_queue(self):
        test = self.lead_test()
        self.env[MODEL_MACHINE_BOOKING]._plan(self.department)
        test.outsourcing_suggested = False
        proposals = test.booking_ids._open()
        self.assertEqual(test.status, "waiting")
        self.assertTrue(proposals)

        action = self.wizard(test, self.northern_way, REASON).action_outsource()

        dispatch = test.dispatch_ids
        self.assert_opens(action, dispatch)
        self.assertEqual(test.status, "outsourced")
        self.assertEqual((dispatch.subcontractor_id, dispatch.status), (self.northern, "draft"))
        self.assertEqual(test.emergency_outsource_reason, REASON)
        self.assertEqual(test._latest_testing_task().status, "cancelled")
        self.assertEqual(set(proposals.mapped("status")), {"cancelled"})
        self.assertFalse(test.booking_ids._open())
        self.assertIn(test, dispatch.sample_test_ids)
        self.assertNotIn(test, self.suggestions())

    def test_outsourcing_straight_away_with_an_empty_reason_leaves_the_test_unchanged(self):
        self.test.outsourcing_suggested = False

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.northern_way, ""),
            self.test,
            "Give a reason for outsourcing the test straight away.",
        )

        self.assertEqual(self.test.status, "assigned")

    def test_outsourcing_straight_away_with_a_reason_of_spaces_leaves_the_test_unchanged(self):
        self.test.outsourcing_suggested = False

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.northern_way, "   "),
            self.test,
            "Give a reason for outsourcing the test straight away.",
        )

        self.assertEqual(self.test.status, "assigned")

    def test_a_test_with_a_result_is_not_outsourced_straight_away_and_stays_unchanged(self):
        booking = self.schedule(self.test, self.tester)
        self.as_person(booking, self.tester).action_start()
        self.enter()
        self.test.outsourcing_suggested = False

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.northern_way, REASON),
            self.test,
            f"{self.test.display_name} already has a result, so it cannot be outsourced.",
        )

        self.assertEqual(self.test.status, "testing")

    def test_a_suggestion_for_a_test_with_a_result_is_not_accepted_and_the_test_stays_unchanged(self):
        booking = self.schedule(self.test, self.tester)
        self.as_person(booking, self.tester).action_start()
        self.enter()
        self.test.outsourcing_suggested = True

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.northern_way),
            self.test,
            f"{self.test.display_name} already has a result, so it cannot be outsourced.",
        )

        self.assertEqual(self.test.status, "testing")

    def test_an_approved_test_is_not_outsourced_straight_away(self):
        self.env.flush_all()
        self.env.cr.execute("UPDATE medilab_sample_test SET status = 'approved' WHERE id = %s", [self.test.id])
        self.test.invalidate_recordset(["status"])
        self.test.outsourcing_suggested = False

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.northern_way, REASON),
            self.test,
            "Only a sample test that is waiting, assigned or in testing can be outsourced straight away: "
            f"{self.test.display_name}",
        )

    def test_accepting_a_suggestion_through_another_method_is_refused_and_the_test_stays_unchanged(self):
        icp = self.icp_northern()
        test = self.lead_test(self.tester, accepted=self.pair, suggested=True)

        self.assert_outsourcing_refused(
            self.wizard(test, icp),
            test,
            f"{icp.display_name} tests {self.test.display_name} with another method than the one the customer accepted; outsourcing "
            "through it needs a revised quotation the customer accepts.",
        )

        self.assertEqual((test.status, test.parameter_method_id), ("assigned", self.pair))

    def test_outsourcing_straight_away_through_another_method_is_refused_and_the_test_stays_unchanged(self):
        icp = self.icp_northern()
        test = self.lead_test(self.tester, accepted=self.pair)

        self.assert_outsourcing_refused(
            self.wizard(test, icp, REASON),
            test,
            f"{icp.display_name} tests {self.test.display_name} with another method than the one the customer accepted; outsourcing "
            "through it needs a revised quotation the customer accepts.",
        )

        self.assertEqual((test.status, test.parameter_method_id), ("assigned", self.pair))

    def test_a_suggestion_is_not_accepted_for_an_archived_subcontractor(self):
        self.archive_in_use(self.coastal_way.subcontractor_id)

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.coastal_way),
            self.test,
            f"{self.coastal_way.display_name} is not a subcontracted way of testing {self.test.display_name} whose subcontractor can "
            "be chosen for it.",
        )

        self.assertEqual(self.test.status, "assigned")

    def test_a_suggestion_is_not_accepted_for_the_request_own_customer_as_subcontractor(self):
        own = self.env[MODEL_SUBCONTRACTOR].create({"partner_id": self.customer.partner_id.id})
        own_way = self.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": self.parameter.id, "method_id": self.method.id, "subcontractor_id": own.id}
        )
        self.offer(self.parameter, self.sample_type, own_way)

        self.assert_outsourcing_refused(
            self.wizard(self.test, own_way),
            self.test,
            f"{own_way.display_name} is not a subcontracted way of testing {self.test.display_name} whose subcontractor can be chosen "
            "for it.",
        )

        self.assertEqual(self.test.status, "assigned")

    def test_another_department_does_not_outsource_a_test_straight_away_and_it_stays_unchanged(self):
        outsider = self.create_person(
            "Vo Thi Hoa",
            self.microbiology,
            "hoa.vo",
            permissions=("sample_test.read.all", "sample_test.edit.all", "subcontract_dispatch.read.all"),
        )
        self.test.outsourcing_suggested = False

        self.assert_outsourcing_refused(
            self.wizard(self.test, self.northern_way, REASON, outsider),
            self.test,
            f"Only the department testing {self.test.display_name} can outsource it straight away.",
        )

        self.assertEqual(self.test.status, "assigned")

    def test_an_outsourced_test_without_an_active_dispatch_moves_into_the_northern_draft_dispatch(self):
        self.as_person(self.outsource(way=self.southern_way), self.head).action_cancel()
        self.assertTrue(self.test.can_move_subcontractor)

        action = self.wizard(self.test, self.northern_way).action_outsource()

        dispatch = self.test._active_dispatches()
        self.assert_opens(action, dispatch)
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(self.test.subcontractor_id, self.northern)
        self.assertEqual((dispatch.subcontractor_id, dispatch.status), (self.northern, "draft"))
        self.assertIn(self.test, dispatch.sample_test_ids)
        self.assertNotIn(self.test, self.suggestions())

    def test_a_suggested_test_outsourced_with_a_reason_keeps_the_reason_and_leaves_its_bookings(self):
        booking = self.schedule(self.test, self.tester)
        self.test.outsourcing_suggested = True

        action = self.wizard(self.test, self.northern_way, REASON).action_outsource()

        dispatch = self.test.dispatch_ids
        self.assert_opens(action, dispatch)
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual((dispatch.subcontractor_id, dispatch.status), (self.northern, "draft"))
        self.assertEqual(self.test.emergency_outsource_reason, REASON)
        self.assertEqual(self.task.status, "cancelled")
        self.assertEqual(booking.status, "cancelled")
        self.assertIn(self.test, dispatch.sample_test_ids)
        self.assertNotIn(self.test, self.suggestions())

    # UT-WF05-02 Send or hand over a dispatch

    def test_the_sample_delivery_staff_take_the_dispatch_themselves(self):
        self.arsenic_for_northern()
        dispatch = self.draft()
        wizards = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH_HANDOVER], self.courier)

        wizards.create({"dispatch_id": dispatch.id}).action_hand_over()

        self.assertEqual(dispatch.status, "sent")
        self.assertEqual(str(dispatch.sent_date), "2026-10-12")
        self.assertEqual(dispatch.courier_id, self.courier)
        self.assertFalse(dispatch.delivery_service)
        self.assert_listed_as_sent(dispatch)
        self.assertEqual(str(dispatch.expected_date), NORTHERN_EXPECTED)

    def test_the_sample_delivery_staff_hand_the_dispatch_to_a_delivery_service(self):
        dispatch = self.draft()
        wizards = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH_HANDOVER], self.courier)

        wizards.create(
            {"dispatch_id": dispatch.id, "delivery_service": "Viettel Post", "tracking_number": "VTP 8402 1157 2210"}
        ).action_hand_over()

        self.assertEqual(dispatch.status, "sent")
        self.assertEqual(str(dispatch.sent_date), "2026-10-12")
        self.assertEqual(dispatch.courier_id, self.courier)
        self.assertEqual(dispatch.delivery_service, "Viettel Post")
        self.assertEqual(dispatch.tracking_number, "VTP 8402 1157 2210")
        self.assert_listed_as_sent(dispatch)
        self.assertEqual(str(dispatch.expected_date), NORTHERN_EXPECTED)

    def test_a_dispatch_without_sample_tests_is_not_sent(self):
        dispatch = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.head).create(
            {"subcontractor_id": self.northern.id, "courier_id": self.courier.id}
        )

        self.assert_send_refused(dispatch, f"Add the sample tests to {dispatch.code} before sending it.")

    def test_an_expected_date_equal_to_the_date_sent_is_kept(self):
        dispatch = self.draft()
        dispatch.expected_date = "2026-10-12"

        dispatch.action_send()

        self.assertEqual(dispatch.status, "sent")
        self.assertEqual(str(dispatch.sent_date), "2026-10-12")
        self.assertEqual(dispatch.courier_id, self.courier)
        self.assertEqual(str(dispatch.expected_date), "2026-10-12")
        self.assert_listed_as_sent(dispatch)

    def test_an_expected_date_before_the_date_sent_is_refused(self):
        dispatch = self.draft()
        dispatch.expected_date = "2026-10-11"

        self.assert_send_refused(
            dispatch, f"Enter when the results of {dispatch.code} are expected back, not before it is sent."
        )

    def test_a_dispatch_to_an_archived_subcontractor_stays_a_draft(self):
        dispatch = self.draft()
        self.archive_in_use(self.northern)

        self.assert_send_refused(dispatch, "Northern Testing Laboratory cannot be chosen: it is archived.")

    def test_a_dispatch_whose_default_contact_is_archived_stays_a_draft(self):
        contact = self.env["res.partner"].create({"name": "Pham Van Duc", "parent_id": self.northern.partner_id.id})
        self.northern.contact_person_id = contact
        dispatch = self.draft()
        contact.active = False

        self.assert_send_refused(
            dispatch,
            f"The default contact person of Northern Testing Laboratory is archived. Choose another before sending "
            f"{dispatch.code}.",
        )

    def test_send_and_hand_over_are_offered_to_no_other_user_on_a_draft_dispatch(self):
        dispatch = self.draft()
        reader = self.create_person(
            "Tran Van Doc", self.department, "doc.tran", permissions=("subcontract_dispatch.read.all",)
        )

        self.assertTrue(self.offered(dispatch, self.head, "Send"))
        self.assertTrue(self.offered(dispatch, self.courier, "Hand Over"))
        for label in ("Send", "Hand Over"):
            with self.subTest(label=label):
                self.assertFalse(self.offered(dispatch, reader, label))
        self.assertEqual(dispatch.status, "draft")

    def test_send_and_hand_over_are_not_offered_on_a_sent_dispatch(self):
        dispatch = self.send_dispatch(self.outsource())

        for person in (self.head, self.courier):
            for label in ("Send", "Hand Over"):
                with self.subTest(person=person.name, label=label):
                    self.assertFalse(self.offered(dispatch, person, label))
        self.assertEqual(dispatch.status, "sent")

    # UT-WF05-03 Cancel a dispatch or record a failed delivery

    def test_cancelling_a_draft_dispatch_keeps_its_tests_outsourced_for_a_new_dispatch(self):
        dispatch = self.draft()

        dispatch.action_cancel()

        self.assertEqual(dispatch.status, "cancelled")
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(self.new_dispatch_with(self.test).sample_test_ids, self.test)

    def test_cancelling_a_sent_dispatch_keeps_its_tests_outsourced_for_a_new_dispatch(self):
        dispatch = self.send_dispatch(self.outsource())

        dispatch.action_cancel()

        self.assertEqual(dispatch.status, "cancelled")
        self.assertEqual(self.test.status, "outsourced")
        self.assertEqual(self.new_dispatch_with(self.test).sample_test_ids, self.test)

    def test_a_cancelled_dispatch_is_not_cancelled_again(self):
        dispatch = self.draft()
        dispatch.action_cancel()

        self.assertFalse(self.offered(dispatch, self.head, "Cancel Dispatch"))
        with self.assertRaises(UserError) as refusal:
            dispatch.action_cancel()

        self.assertEqual(refusal.exception.args[0], "Only a draft or sent dispatch can be cancelled.")
        self.assertEqual(dispatch.status, "cancelled")

    def test_the_head_records_a_failed_delivery_and_the_heads_are_told(self):
        arsenic = self.arsenic_for_northern(department=self.microbiology)
        dispatch = self.send_dispatch(self.outsource())
        self.assertTrue(self.offered(dispatch, self.head, "Delivery Failed"))

        self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH_FAILURE], self.head).create(
            {"dispatch_id": dispatch.id, "reason": FAILURE}
        ).action_confirm()

        self.assertEqual(dispatch.status, "cancelled")
        self.assertEqual(dispatch.failure_reason, FAILURE)
        self.assertEqual((self.test | arsenic).mapped("status"), ["outsourced", "outsourced"])
        message = self.failure_messages(dispatch)
        self.assertEqual(len(message), 1)
        self.assertIn(
            f"The delivery of {dispatch.code} to Northern Testing Laboratory failed: {FAILURE} Its sample tests stay "
            "outsourced; ask for the samples again and put them in a new dispatch.",
            message.body or "",
        )
        self.assertIn(self.microbiologist.user_id.partner_id, message.notification_ids.res_partner_id)
        self.assertEqual(self.new_dispatch_with(self.test).sample_test_ids, self.test)

    def test_an_empty_failure_reason_is_refused_and_the_dispatch_stays_sent(self):
        dispatch = self.send_dispatch(self.outsource())
        carried = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.courier).browse(dispatch.id)

        with self.assertRaises(UserError) as refusal:
            carried._report_failed_delivery("")

        self.assertEqual(refusal.exception.args[0], "Give the reason the delivery failed.")
        self.assertEqual(dispatch.status, "sent")
        self.assertFalse(dispatch.failure_reason)

    def test_a_failed_delivery_is_not_recorded_on_a_draft_dispatch(self):
        dispatch = self.draft()
        carried = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.courier).browse(dispatch.id)

        self.assertFalse(self.offered(dispatch, self.courier, "Delivery Failed"))
        with self.assertRaises(UserError) as refusal:
            carried._report_failed_delivery(FAILURE)

        self.assertEqual(
            refusal.exception.args[0],
            f"Only the sample delivery staff carrying {dispatch.code}, or a person who edits dispatches, can record "
            "that its delivery failed.",
        )
        self.assertEqual(dispatch.status, "draft")
        self.assertFalse(dispatch.failure_reason)

    def test_a_tester_who_reads_dispatches_does_not_record_a_failed_delivery(self):
        dispatch = self.send_dispatch(self.outsource())
        self.grant(self.tester, "subcontract_dispatch.read.all")
        read = self.as_person(self.env[MODEL_SUBCONTRACT_DISPATCH], self.tester).browse(dispatch.id)

        self.assertFalse(self.offered(dispatch, self.tester, "Delivery Failed"))
        with self.assertRaises(UserError) as refusal:
            read._report_failed_delivery(FAILURE)

        self.assertEqual(
            refusal.exception.args[0],
            f"Only the sample delivery staff carrying {dispatch.code}, or a person who edits dispatches, can record "
            "that its delivery failed.",
        )
        self.assertEqual(dispatch.status, "sent")
        self.assertFalse(dispatch.failure_reason)

    # UT-WF05-04 Enter a result as the subcontractor: the lowest value

    def test_a_subcontractor_result_of_zero_shows_its_author_and_waits_for_approval(self):
        result = self.enter_on_portal(self.received_dispatch(), "0")

        self.assertEqual(result.value, 0)
        self.assertEqual(result.entered_by_id, self.northern_user)
        self.assertEqual(result.status, "requested")
        self.assertEqual(self.test.status, "result_entered")
        self.assertEqual(self.sent_messages(result).notification_ids.res_partner_id, self.head.user_id.partner_id)

    def test_a_subcontractor_result_just_below_zero_is_refused_and_the_test_stays_outsourced(self):
        dispatch = self.received_dispatch()

        with self.assertRaises(UserError) as refusal:
            self.enter_on_portal(dispatch, "-0.001")

        self.assertIn(
            'cannot be negative; enter a measurement below the LOD as a text, such as "< LOD".',
            refusal.exception.args[0],
        )
        self.assertFalse(self.test.result_ids)
        self.assertEqual(self.test.status, "outsourced")

    # UT-WF05-05 Enter an outsourced result as lab QA

    def test_a_lab_qa_enters_and_sends_the_result_of_a_received_dispatch(self):
        self.received_dispatch()
        self.assertTrue(self.offered(self.test, self.tester, "Enter Result"))

        result = self.enter()
        self.send(result)

        self.assertEqual(result.entered_by_id, self.tester.user_id)
        self.assertEqual(result.status, "requested")
        self.assertEqual(self.test.status, "result_entered")
        self.assertEqual(self.sent_messages(result).notification_ids.res_partner_id, self.head.user_id.partner_id)

    def test_a_lab_qa_enters_and_sends_a_result_once_the_subcontractor_result_is_rejected(self):
        rejected = self.enter_on_portal(self.received_dispatch(), "0.008")
        self.as_person(rejected, self.head).action_reject("The blank was contaminated.")
        self.assertTrue(self.offered(self.test, self.tester, "Enter Result"))

        result = self.enter()
        self.send(result)

        self.assertEqual(result.entered_by_id, self.tester.user_id)
        self.assertEqual(result.status, "requested")
        self.assertEqual(self.test.status, "result_entered")
        self.assertEqual(self.sent_messages(result).notification_ids.res_partner_id, self.head.user_id.partner_id)

    def test_a_lab_qa_enters_no_result_for_a_cancelled_outsourced_test(self):
        self.received_dispatch()
        self.request.sudo().action_cancel()
        self.assertEqual(self.test.status, "cancelled")

        self.assert_no_result_entry(
            f"A result is entered only for a received sample while {self.test.display_name} is waiting, assigned, in testing or "
            "outsourced."
        )

    def test_a_lab_qa_enters_no_result_for_an_approved_outsourced_test(self):
        result = self.enter_on_portal(self.received_dispatch(), "0.008")
        self.as_person(result, self.head).conclusion = "pass"
        self.approve(result)
        self.assertEqual(self.test.status, "approved")

        self.assert_no_result_entry(
            f"A result is entered only for a received sample while {self.test.display_name} is waiting, assigned, in testing or "
            "outsourced."
        )

    def test_a_lab_qa_enters_no_result_while_the_sample_is_on_hold(self):
        self.received_dispatch()
        self.sample.status = "on_hold"

        self.assert_no_result_entry(
            f"A result is entered only for a received sample while {self.test.display_name} is waiting, assigned, in testing or "
            "outsourced."
        )
