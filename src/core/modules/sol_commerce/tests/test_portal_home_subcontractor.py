from secrets import token_urlsafe

from lxml import html

from odoo.tests import HttpCase, tagged

from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.dispatch_case import DispatchCase

NAVIGATION = "//ul[contains(@class, 'o_medilab_portal_navigation')]//a/@href"
CARDS = "//a[contains(@class, 'o_medilab_home_card') and not(contains(@class, 'o_medilab_home_figure'))]"
FIGURES = "//a[contains(@class, 'o_medilab_home_figure')]"
AWAITING = "//section[contains(@class, 'o_medilab_home_awaiting')]"
DUE = "//section[contains(@class, 'o_medilab_home_due')]"
REJECTED = "//section[contains(@class, 'o_medilab_home_rejected')]"


@tagged("post_install", "-at_install")
class TestPortalHomeSubcontractor(HttpCase, DispatchCase):
    """A subcontractor's person sees the work on their dispatches on the portal home, and never the customer."""

    def setUp(self):
        super().setUp()
        self.sign_in(self.northern_user)

    def sign_in(self, user):
        # A throwaway password, so no credential is written in the code.
        secret = token_urlsafe(16)
        user.password = secret
        self.authenticate(user.login, secret)

    def home(self):
        response = self.url_open("/my")
        self.assertEqual(response.status_code, 200)
        return assert_instance(html.fromstring(response.text), html.HtmlElement)

    def texts(self, path, page=None):
        found = (page if page is not None else self.home()).xpath(path)
        if not isinstance(found, list):
            self.fail(f"{path} matches no values.")
        return [str(value) for value in found]

    def words(self, path, page=None):
        return " ".join(self.texts(f"{path}//text()", page)).split()

    def figures(self, page=None):
        figures = (page if page is not None else self.home()).xpath(FIGURES)
        self.assertIsInstance(figures, list)
        return [
            (str(figure.get("href")), " ".join(figure.text_content().split()))
            for figure in figures
            if isinstance(figure, html.HtmlElement)
        ]

    def test_the_header_offers_the_dispatches_and_the_account(self):
        self.assertEqual(self.texts(NAVIGATION), ["/my/dispatches", "/my/account"])

    def test_the_home_shows_the_dispatches_before_the_first_one_and_no_card(self):
        page = self.home()

        self.assertEqual(self.texts(f"{CARDS}/@href", page), [])
        self.assertEqual(
            self.figures(page),
            [
                ("/my/dispatches", "0 All dispatches"),
                ("/my/dispatches?status=sent", "0 Awaiting receipt"),
                ("/my/dispatches?status=due", "0 Results due"),
                ("/my/dispatches?status=overdue", "0 Overdue"),
            ],
        )
        self.assertIn("No dispatch is waiting for you to confirm its receipt.", " ".join(self.words(AWAITING, page)))
        self.assertIn("No received dispatch is waiting for results.", " ".join(self.words(DUE, page)))
        self.assertIn("No result of yours was rejected.", " ".join(self.words(REJECTED, page)))

    def test_a_sent_dispatch_is_confirmed_received_from_the_home(self):
        dispatch = self.send_dispatch(self.outsource())
        page = self.home()

        self.assertIn(dispatch.code, self.words(AWAITING, page))
        self.assertIn(("/my/dispatches?status=sent", "1 Awaiting receipt"), self.figures(page))
        forms = self.texts(f"{AWAITING}//form/@action", page)
        self.assertEqual(forms, [f"/my/dispatches/{dispatch.id}/receive"])
        token = self.texts(f"{AWAITING}//form//input[@name='csrf_token']/@value", page)

        self.url_open(forms[0], data={"csrf_token": token[0]})

        dispatch.invalidate_recordset(["status"])
        self.assertEqual(dispatch.status, "received")
        page = self.home()
        self.assertNotIn(dispatch.code, self.words(AWAITING, page))
        self.assertIn(dispatch.code, self.words(DUE, page))

    def assert_each_figure_lists_what_it_counts(self):
        for url, text in self.figures():
            with self.subTest(figure=text):
                rows = html.fromstring(self.url_open(url).text).xpath("//table/tbody/tr")
                self.assertIsInstance(rows, list)
                self.assertEqual(len(rows), int(text.split()[0]))

    def test_each_figure_lists_the_dispatches_it_counts(self):
        # Expected on 2026-10-16, so overdue today.
        dispatch = self.receive_dispatch(self.outsource())
        self.assertIn("1 Overdue", [text for _url, text in self.figures()])
        self.assert_each_figure_lists_what_it_counts()

        self.enter_on_portal(dispatch, "7")

        self.assertIn("0 Overdue", [text for _url, text in self.figures()])
        self.assert_each_figure_lists_what_it_counts()

    def test_a_rejected_result_shows_its_reason_and_never_the_customer(self):
        dispatch = self.receive_dispatch(self.outsource())
        result = self.enter_on_portal(dispatch, "7")
        self.as_person(result, self.head).action_reject("The blank was contaminated; measure it again.")

        response = self.url_open("/my")
        page = assert_instance(html.fromstring(response.text), html.HtmlElement)

        rejected = " ".join(self.words(REJECTED, page))
        self.assertIn(self.sample.code, rejected)
        self.assertIn("The blank was contaminated; measure it again.", rejected)
        self.assertEqual(self.texts(f"{REJECTED}//a/@href", page), [f"/my/dispatches/{dispatch.id}"])
        self.assertNotIn(self.customer.name, response.text)
        self.assertNotIn(self.sample.customer_sample_name, response.text)

    def test_another_subcontractor_sees_none_of_the_dispatches(self):
        dispatch = self.send_dispatch(self.outsource())
        self.sign_in(self.southern_user)

        response = self.url_open("/my")

        self.assertNotIn(dispatch.code, response.text)
        self.assertNotIn(self.sample.code, response.text)
