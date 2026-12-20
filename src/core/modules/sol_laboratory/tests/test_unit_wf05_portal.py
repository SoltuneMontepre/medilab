import re
from secrets import token_urlsafe

from odoo.tests import HttpCase, tagged
from odoo.tools.misc import format_date

from .dispatch_case import DispatchCase, page_body
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT


@tagged("post_install", "-at_install")
class TestUnitWf05Portal(HttpCase, DispatchCase):
    """The decision table of UT-WF05-04: Nguyen Thi Lan of Northern confirms receipt of a dispatch and enters the
    result of its lead test on the portal."""

    def sign_in(self, user=None):
        user = user or self.northern_user
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

    def page(self, dispatch):
        return self.url_open(f"/my/dispatches/{dispatch.id}")

    @staticmethod
    def plain(page):
        """The text of the page without its markup, its blanks collapsed."""
        return " ".join(re.sub(r"<[^>]+>", "", page.text).split())

    def csrf_token(self):
        token = re.search(r'name="csrf_token" value="([^"]+)"', self.url_open("/my/account").text)
        if token is None:
            self.fail("The portal page has no CSRF token.")
        return token.group(1)

    def post_result(self, dispatch, value="", value_text="", kind=""):
        return self.url_open(
            f"/my/dispatches/{dispatch.id}/results",
            data={
                "csrf_token": self.csrf_token(),
                "sample_test_id": str(self.test.id),
                "value": value,
                "value_text": value_text,
                "result_kind": kind,
            },
        )

    def results(self):
        self.env.invalidate_all()
        return self.test.result_ids

    def assert_refused(self, page, dispatch, message):
        self.assertTrue(page.url.endswith(f"/my/dispatches/{dispatch.id}"))
        self.assertIn(message, self.plain(page))

    def assert_entered(self, page, result):
        shown = self.plain(page)
        self.assertIn(result.value_display, shown)
        self.assertIn("Entered by Nguyen Thi Lan", shown)
        self.assertEqual(result.entered_by_id, self.northern_user)
        self.assertEqual(result.status, "requested")

    def test_a_result_entered_before_receipt_is_refused_and_no_value_field_is_offered(self):
        dispatch = self.send_dispatch(self.outsource())
        self.sign_in()
        self.assertNotIn('name="value"', self.page(dispatch).text)

        refused = self.post_result(dispatch, "4.6")

        self.assert_refused(refused, dispatch, f"Confirm receipt of {dispatch.code} before entering its results.")
        self.assertFalse(self.results())
        self.assertEqual(dispatch.status, "sent")

    def test_a_number_entered_on_the_portal_shows_with_its_author_and_waits_for_approval(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in()

        page = self.post_result(dispatch, "4.6")

        result = self.results()
        self.assertEqual(result.value, 4.6)
        self.assert_entered(page, result)

    def test_a_decimal_comma_entered_on_the_portal_is_stored_as_a_number(self):
        self.northern_way._applicability(self.sample_type).result_decimals = 2
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in()

        page = self.post_result(dispatch, "0,008")

        result = self.results()
        self.assertEqual(result.value, 0.008)
        self.assertEqual(result.value_decimals, 3)
        self.assertIn("0.008", self.plain(page))
        self.assert_entered(page, result)

    def test_a_result_reported_not_detected_on_the_portal_is_shown_as_the_system_writes_it(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in()
        self.assertNotIn('name="value_text"', self.page(dispatch).text)

        page = self.post_result(dispatch, "", "", "not_detected")

        result = self.results()
        self.assertEqual((result.result_kind, result.value_display), ("not_detected", "ND"))
        self.assert_entered(page, result)

    def test_a_description_is_entered_on_the_portal_for_a_descriptive_way(self):
        self.northern_way.result_nature = "descriptive"
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in()
        self.assertNotIn('name="value"', self.page(dispatch).text)

        page = self.post_result(dispatch, "", "Colourless")

        result = self.results()
        self.assertEqual((result.result_kind, result.value_text), ("descriptive", "Colourless"))
        self.assert_entered(page, result)

    def test_a_value_that_is_not_a_number_is_refused_on_the_portal(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in()

        refused = self.post_result(dispatch, "abc")

        self.assert_refused(refused, dispatch, "abc is not a number.")
        self.assertFalse(self.results())

    def test_an_empty_value_and_text_are_refused_on_the_portal(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.sign_in()

        refused = self.post_result(dispatch)

        self.assert_refused(
            refused, dispatch, "Enter the measured value, or report the result below the LOQ or not detected."
        )
        self.assertFalse(self.results())

    def test_a_second_result_is_refused_on_the_portal_and_the_first_is_kept(self):
        dispatch = self.receive_dispatch(self.outsource())
        first = self.enter_on_portal(dispatch, "4.6")
        self.sign_in()
        self.assertNotIn('name="value"', self.page(dispatch).text)

        refused = self.post_result(dispatch, "4.7")

        self.assert_refused(refused, dispatch, f"The result of {self.test.display_name} is already entered.")
        self.assertEqual(self.results(), first)
        self.assertEqual(first.value, 4.6)

    def test_a_new_result_entered_on_the_portal_after_a_rejection_shows_with_its_author(self):
        dispatch = self.receive_dispatch(self.outsource())
        rejected = self.enter_on_portal(dispatch, "7")
        self.as_person(rejected, self.head).action_reject("The blank was contaminated; measure it again.")
        self.sign_in()

        page = self.post_result(dispatch, "4.6")

        result = self.results() - rejected
        self.assertEqual(result.value, 4.6)
        self.assertTrue(result.is_reported)
        self.assert_entered(page, result)

    def test_a_cancelled_test_offers_no_value_field_and_takes_no_result_on_the_portal(self):
        dispatch = self.receive_dispatch(self.outsource())
        self.request.sudo().action_cancel()
        self.sign_in()

        page = self.page(dispatch)
        self.post_result(dispatch, "4.6")

        self.assertIn("Cancelled", self.plain(page))
        self.assertNotIn('name="value"', page.text)
        self.assertFalse(self.results())
        self.assertFalse(self.env[MODEL_TEST_RESULT].search([("sample_test_id", "=", self.test.id)]))

    def test_a_draft_or_cancelled_dispatch_of_the_subcontractor_redirects_to_the_dispatches(self):
        cancelled = self.send_dispatch(self.outsource())
        cancelled.action_cancel()
        draft = self.arsenic_dispatch()
        self.sign_in()

        for dispatch in (draft, cancelled):
            with self.subTest(status=dispatch.status):
                page = self.page(dispatch)
                self.assertTrue(page.url.endswith("/my/dispatches"))
                self.assertNotIn(dispatch.code, page_body(page.text))
                self.assertNotIn(self.sample.code, page_body(page.text))

    def arsenic_dispatch(self):
        """The Northern draft dispatch of an arsenic test of the sample."""
        other = self.add_test()
        way = self.northern_way.copy({"parameter_id": other.parameter_id.id})
        self.offer(other.parameter_id, self.sample_type, way)
        other.outsourcing_suggested = True
        dispatch = self.outsource(other, way)
        self.assertEqual((dispatch.status, dispatch.sample_test_ids), ("draft", other))
        return dispatch

    def test_confirming_receipt_of_a_received_dispatch_again_is_refused(self):
        dispatch = self.receive_dispatch(self.outsource())
        received = dispatch.received_date
        self.sign_in()
        self.assertIn(f"Received {format_date(self.env, received)}", self.plain(self.page(dispatch)))

        refused = self.url_open(f"/my/dispatches/{dispatch.id}/receive", data={"csrf_token": self.csrf_token()})

        self.assert_refused(refused, dispatch, "Only a sent dispatch can be received.")
        self.env.invalidate_all()
        self.assertEqual((dispatch.status, dispatch.received_date), ("received", received))
