from lxml import etree

from odoo.tests import tagged

from .result_case import ResultCase
from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_RESULT

REASON = "The blank read above the limit of detection."


@tagged("post_install", "-at_install")
class TestTestResultRejectionReview(ResultCase):
    """A rejected result stays on record with its review: whoever opens it reads who rejected it, when and why."""

    def rejected(self):
        result = self.enter()
        self.send(result)
        self.as_person(result, self.head).action_reject(REASON)
        return result

    def test_the_tester_reads_who_rejected_the_result_when_and_why(self):
        result = self.as_person(self.rejected(), self.tester)

        self.assertEqual(result.status, "rejected")
        self.assertEqual(result.rejection_reason, REASON)
        self.assertEqual(result.rejected_by, self.head.name)
        self.assertTrue(result.rejected_at)

    def test_the_result_form_shows_the_tester_the_review(self):
        views = self.as_person(self.env[MODEL_TEST_RESULT], self.tester).get_views([(False, "form")])
        form = etree.fromstring(views["views"]["form"]["arch"])

        for name in ("rejection_reason", "rejected_by", "rejected_at"):
            with self.subTest(field=name):
                self.assertTrue(form.xpath(f"//field[@name='{name}']"))

    def test_a_result_that_is_not_rejected_has_no_review(self):
        result = self.enter()
        self.send(result)
        self.approve(result)

        self.assertEqual((result.rejection_reason, result.rejected_by, result.rejected_at), (False, False, False))
