from odoo.tests import tagged

from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.models import MODEL_RES_LANG, MODEL_TASK, MODEL_TEST_REPORT
from odoo.addons.sol_laboratory.constants.tasks import REPORT_DRAFTED_TRIGGER

ENGLISH = "en_US"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestTaskNamesByLanguage(RequestCase):
    """A task the system names after its document reads the document's name in each language, even when the document
    was named in another language first (SH-08)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env[MODEL_RES_LANG]._activate_lang(VIETNAMESE)
        cls.parameter.update_field_translations("name", {VIETNAMESE: "Chì (Pb)"})

    def test_a_report_signing_task_names_the_draft_report_in_each_language(self):
        self.request.action_confirm()
        report = self.env[MODEL_TEST_REPORT].create(
            {"request_id": self.request.id, "language": self.request.report_language}
        )
        english = report.with_context(lang=ENGLISH).display_name

        task = self.env[MODEL_TASK]._create_for_event(REPORT_DRAFTED_TRIGGER, document=report)

        self.assertEqual(english, f"Draft report of {self.request.code}")
        self.assertEqual(task.with_context(lang=ENGLISH).name, f"Report signing: {english}")
        self.assertEqual(
            task.with_context(lang=VIETNAMESE).name, f"Ký phiếu kết quả: Phiếu kết quả nháp của {self.request.code}"
        )

    def test_a_testing_task_names_the_parameter_in_each_language(self):
        self.request.action_confirm()
        test = self.sample.test_ids
        test.parameter_id.with_context(lang=ENGLISH).display_name

        task = test._open_testing_task(self.department)

        self.assertEqual(task.with_context(lang=ENGLISH).name, f"{self.sample.code}: Lead (Pb)")
        self.assertEqual(task.with_context(lang=VIETNAMESE).name, f"{self.sample.code}: Chì (Pb)")
