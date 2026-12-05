from unittest.mock import patch

from freezegun import freeze_time

from odoo.tests import tagged

from .scheduling_case import MONDAY, SchedulingCase
from odoo.addons.sol_laboratory.constants.models import MODEL_MAIL_MESSAGE, MODEL_RES_LANG, MODEL_SAMPLE_TEST

VIETNAMESE = "vi_VN"


@freeze_time(MONDAY)
@tagged("post_install", "-at_install")
class TestSampleTestDisplayName(SchedulingCase):
    """A sample test is named after its sample's code and its parameter in the reader's language, and so is the notice
    that it is at risk."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env[MODEL_RES_LANG]._activate_lang(VIETNAMESE)
        cls.parameter.update_field_translations("name", {VIETNAMESE: "Chì (Pb)"})

    def test_a_test_is_named_after_its_parameter_in_each_language(self):
        english = self.test.with_context(lang="en_US")
        vietnamese = self.test.with_context(lang=VIETNAMESE)
        code = self.test.sample_id.code

        self.assertEqual(english.display_name, f"{code} · {english.parameter_id.display_name}")
        self.assertEqual(vietnamese.display_name, f"{code} · Chì (Pb)")
        self.assertNotEqual(english.display_name, vietnamese.display_name)

    def test_a_test_is_searchable_by_its_sample_code(self):
        tests = self.env[MODEL_SAMPLE_TEST].search([("display_name", "ilike", self.test.sample_id.code)])

        self.assertIn(self.test, tests)

    def test_the_at_risk_notice_names_the_test_in_each_readers_language(self):
        self.testing_task(self.test, self.tester)
        messages = self.env[MODEL_MAIL_MESSAGE]
        with patch.object(type(messages), "raise_event", autospec=True) as told:
            self.test._flag_at_risk()

        body = told.call_args.args[4]
        self.assertIn("Chì (Pb)", body(self.env(context={"lang": VIETNAMESE})))
        self.assertNotIn("Chì (Pb)", body(self.env(context={"lang": "en_US"})))
