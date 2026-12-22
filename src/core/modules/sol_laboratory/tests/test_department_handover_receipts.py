from odoo.fields import Command
from odoo.tests import tagged

from .request_case import RequestCase
from .test_department_handover import SCANNER_PERMISSIONS, STAFF_PERMISSIONS
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_DEPARTMENT,
    MODEL_DEPARTMENT_HANDOVER,
    MODEL_PARAMETER_METHOD,
    MODEL_PERMISSION,
    MODEL_PERSON,
    MODEL_SAMPLE_HANDOVER,
    MODEL_SAMPLE_TEST,
)
from odoo.addons.sol_laboratory.services.model_lookup import reference_as
from odoo.addons.sol_laboratory.services.record_id import persisted_id
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

MY_TASKS_ACTION = "sol_laboratory.action_medilab_task_mine"
SOFT_RELOAD = {"type": "ir.actions.client", "tag": "soft_reload"}
CLOSE_DIALOG = {"type": "ir.actions.act_window_close"}


@tagged("post_install", "-at_install")
class TestDepartmentHandoverReceipts(RequestCase):
    """After Confirm Handover the dialog stays open on its handovers, reads their statuses again while one is
    delivering and ends with a notice once every department has received its samples."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.request.action_confirm()
        cls.microbiology = cls.env[MODEL_DEPARTMENT].create({"name": "Microbiology"})
        coliforms = cls.create_parameter("Coliforms", cls.group)
        way = cls.env[MODEL_PARAMETER_METHOD].create(
            {"parameter_id": coliforms.id, "method_id": cls.method.id, "department_id": cls.microbiology.id}
        )
        cls.offer(coliforms, cls.sample_type, way)
        cls.env[MODEL_SAMPLE_TEST].create({"sample_id": cls.sample.id, "parameter_id": coliforms.id})
        cls.staff = cls.person("Vo Van Tai", "tai.receipts", STAFF_PERMISSIONS)
        cls.chemist = cls.person("Nguyen Van An", "an.receipts", SCANNER_PERMISSIONS, cls.department)
        cls.microbiologist = cls.person("Tran Thi Binh", "binh.receipts", SCANNER_PERMISSIONS, cls.microbiology)
        cls.sample.with_user(cls.env.ref("sol_laboratory.person_administrator").user_id).action_receive(
            2, cls.env.ref("sol_laboratory.packaging_type_bottle"), "good"
        )
        cls.sample._mark_labels_printed()

    @classmethod
    def person(cls, name, login, permissions, department=None):
        return cls.env[MODEL_PERSON].create(
            {
                "name": name,
                "login": login,
                "department_id": department.id if department else False,
                "permission_ids": [
                    Command.set(
                        [
                            persisted_id(reference_as(cls.env[MODEL_PERMISSION], f"sol_laboratory.permission_{code}"))
                            for code in permissions
                        ]
                    )
                ],
            }
        )

    def confirmed(self, person=None):
        """The dialog of the sample confirmed by the person, sample delivery staff by default, and the notification
        confirming it returned, with its next action."""
        wizard = (
            self.env[MODEL_DEPARTMENT_HANDOVER]
            .with_user((person or self.staff).user_id)
            .create({"sample_ids": [Command.set(self.sample.ids)]})
        )
        params = assert_instance(wizard.action_confirm()["params"], dict)
        return wizard, params, assert_instance(params["next"], dict)

    def progress(self, wizard):
        """The status of each handover the dialog reads while it waits, by handover, and the action ending it, if any."""
        progress = wizard.receipt_progress()
        return dict(assert_instance(progress["statuses"], list)), progress["next"]

    def receive_as(self, person):
        self.env[MODEL_SAMPLE_HANDOVER].with_user(person.user_id).receive_by_label(self.sample.code)

    def test_confirming_keeps_the_dialog_open_on_its_delivering_handovers(self):
        wizard, params, waiting = self.confirmed()

        self.assertEqual(params["title"], "Handover confirmed")
        self.assertEqual(
            (waiting["res_model"], waiting["res_id"], waiting["target"]), (MODEL_DEPARTMENT_HANDOVER, wizard.id, "new")
        )
        self.assertEqual(wizard.handover_ids, self.sample.handover_ids)
        self.assertEqual(len(wizard.handover_ids), 2)
        statuses, ending = self.progress(wizard)
        self.assertEqual(list(statuses.values()), ["delivering", "delivering"])
        self.assertIsNone(ending)

    def test_each_receipt_shows_and_the_dialog_ends_once_every_department_received(self):
        wizard, _params, _waiting = self.confirmed()
        chemistry = wizard.handover_ids.filtered(lambda handover: handover.department_id == self.department)

        self.receive_as(self.chemist)
        statuses, ending = self.progress(wizard)

        self.assertEqual(statuses[chemistry.id], "received")
        self.assertIsNone(ending)
        self.assertEqual(chemistry.received_by_id, self.chemist)

        self.receive_as(self.microbiologist)
        statuses, ending = self.progress(wizard)

        self.assertEqual(list(statuses.values()), ["received", "received"])
        notice = assert_instance(ending, dict)
        params = assert_instance(notice["params"], dict)
        self.assertEqual((notice["tag"], params["title"]), ("display_notification", "All samples were received"))
        self.assertIn(self.sample.code, params["message"])
        # The request has no sample left to hand over, so the dialog leads to My Tasks.
        self.assertEqual(assert_instance(params["next"], dict)["id"], self.env.ref(MY_TASKS_ACTION).id)

    def test_closing_the_dialog_while_it_waits_changes_nothing(self):
        wizard, _params, _waiting = self.confirmed()

        action = wizard.action_close()

        self.assertEqual(action["id"], self.env.ref(MY_TASKS_ACTION).id)
        self.assertEqual(wizard.handover_ids.mapped("status"), ["delivering", "delivering"])

    def test_handovers_taken_back_or_a_dialog_gone_end_the_wait(self):
        wizard, _params, _waiting = self.confirmed()
        self.sample.with_user(self.staff.user_id).action_take_back_handover()

        self.assertEqual(wizard.receipt_progress(), {"statuses": [], "next": SOFT_RELOAD})
        wizard.unlink()
        self.assertEqual(wizard.receipt_progress(), {"statuses": [], "next": CLOSE_DIALOG})
        self.assertEqual(wizard.action_close(), CLOSE_DIALOG)

    def test_the_statuses_are_read_with_the_callers_own_rights(self):
        wizard, _params, _waiting = self.confirmed()
        chemistry = wizard.handover_ids.filtered(lambda handover: handover.department_id == self.department)
        outsider = self.person("Pham Van Doc", "doc.receipts", ("sample_read_all",))

        self.assertEqual(self.progress(wizard.with_user(self.chemist.user_id)), ({chemistry.id: "delivering"}, None))
        self.assertEqual(self.progress(wizard.with_user(outsider.user_id))[0], {})

    def test_a_person_who_may_not_read_handovers_gets_no_waiting_step(self):
        hander = self.person("Le Van Giao", "giao.receipts", ("sample_read_all", "sample_handover_create_all"))

        wizard, _params, ending = self.confirmed(hander)

        self.assertFalse(wizard.sudo().handover_ids)
        self.assertEqual(len(self.sample.handover_ids), 2)
        self.assertEqual(ending["id"], self.env.ref(MY_TASKS_ACTION).id)
