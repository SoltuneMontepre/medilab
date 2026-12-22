from odoo.tests import tagged

from .common import WAY_DURATION, MasterDataCase
from odoo.addons.sol_laboratory.constants.catalog import DEFAULTS_CHECKED, DEFAULTS_CHECKED_BY_PARAMETER
from odoo.addons.sol_laboratory.constants.feasibility import CAUSE_NO_DURATION, CAUSE_NOBODY_AUTHORIZED
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_METHOD,
    MODEL_PARAMETER_AUTHORIZATION,
    MODEL_PARAMETER_METHOD,
    MODEL_PERSON,
    MODEL_SAMPLE_TYPE,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.tasks import WAY_SETUP_ACTION
from odoo.addons.sol_laboratory.tests.assertions import assert_instance
from odoo.addons.sol_laboratory.tests.scheduling_case import calibrated


@tagged("post_install", "-at_install")
class TestWaySetup(MasterDataCase):
    """The case's in-house way, on a sample type it applies to, without a duration, a machine or an authorized tester."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sample_type = cls.env[MODEL_SAMPLE_TYPE].create({"name": "Cosmetics", "code": "LM-COSMETICS"})
        cls.offer(cls.parameter, cls.sample_type, way=cls.pair)
        cls.pair.duration_minutes = 0
        cls.env[MODEL_PARAMETER_AUTHORIZATION].search([("parameter_id", "=", cls.parameter.id)]).unlink()
        cls.analyst = cls.env[MODEL_PERSON].create({"name": "Le Thi Lan", "department_id": cls.department.id})

    def open_tasks(self):
        return self.env[MODEL_TASK].search(
            [
                ("action", "=", WAY_SETUP_ACTION),
                ("document_id", "=", self.pair.id),
                ("status", "not in", ("done", "cancelled")),
            ]
        )

    def test_a_way_that_cannot_be_scheduled_is_not_offered_and_says_what_it_lacks(self):
        causes = [cause for cause, _message in self.pair._setup_gaps()]
        self.assertEqual(causes, [CAUSE_NOBODY_AUTHORIZED, CAUSE_NO_DURATION])

        reason = assert_instance(self.pair._blocked_reason(self.sample_type), str)

        self.assertIn(self.department.display_name, reason)
        self.assertNotIn(self.pair, self.parameter._offered_ways(self.sample_type))
        self.assertTrue(self.parameter._order_refusal(self.sample_type))

    def test_a_way_set_up_is_offered_again(self):
        self.pair.duration_minutes = WAY_DURATION
        self.env[MODEL_PARAMETER_AUTHORIZATION].create(
            {"person_id": self.analyst.id, "parameter_id": self.parameter.id}
        )

        self.assertFalse(self.pair._blocked_reason(self.sample_type))
        self.assertIn(self.pair, self.parameter._offered_ways(self.sample_type))

    def test_a_machine_of_its_method_times_a_way_without_a_duration(self):
        machine = self.env[MODEL_MACHINE].create(calibrated({"code": "INC-1", "name": "Incubator 1"}))
        self.env[MODEL_MACHINE_METHOD].create(
            {"machine_id": machine.id, "method_id": self.method.id, "duration_minutes": 30}
        )

        self.assertEqual([cause for cause, _message in self.pair._setup_gaps()], [CAUSE_NOBODY_AUTHORIZED])

    def test_asking_gives_its_department_one_task_closed_once_the_way_lacks_nothing(self):
        self.pair._ask_setup("S00001")
        self.pair._ask_setup("S00002")

        task = self.open_tasks()
        self.assertEqual(len(task), 1)
        self.assertEqual(task.department_id, self.department)
        self.assertIn("S00001", assert_instance(task.note, str))

        self.pair.duration_minutes = WAY_DURATION
        self.assertEqual(self.open_tasks(), task)

        self.env[MODEL_PARAMETER_AUTHORIZATION].create(
            {"person_id": self.analyst.id, "parameter_id": self.parameter.id}
        )
        self.assertFalse(self.open_tasks())
        self.assertEqual(task.status, "done")

    def test_a_way_set_up_is_not_asked_about(self):
        self.pair.duration_minutes = WAY_DURATION
        self.env[MODEL_PARAMETER_AUTHORIZATION].create(
            {"person_id": self.analyst.id, "parameter_id": self.parameter.id}
        )

        self.assertFalse(self.pair._ask_setup("S00001"))
        self.assertFalse(self.open_tasks())

    def test_archiving_the_way_cancels_its_setup_task(self):
        self.pair._ask_setup("S00001")
        task = self.open_tasks()

        # Archived from its parameter, which checks the defaults of the sample types the way is offered on.
        self.pair.with_context(**{DEFAULTS_CHECKED_BY_PARAMETER: DEFAULTS_CHECKED}).action_archive()

        self.assertEqual(task.status, "cancelled")

    def test_a_setup_task_left_open_for_an_archived_way_is_cancelled(self):
        self.pair._ask_setup("S00001")
        task = self.open_tasks()
        self.archive_in_use(self.pair)

        self.env[MODEL_PARAMETER_METHOD]._cancel_archived_setup()

        self.assertEqual(task.status, "cancelled")
