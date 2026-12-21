from pathlib import Path

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.modules.module import load_script
from odoo.tests import tagged

from .dispatch_case import DispatchCase
from odoo.addons.sol_laboratory.services.record_id import persisted_id

POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.121.0" / "post-migrate.py"

MANAGING_MENUS = (
    "sol_laboratory.menu_task_subcontract_dispatch",
    "sol_laboratory.menu_subcontract_dispatch",
    "sol_laboratory.menu_outsourcing_schedule",
)
CARRY_MENU = "sol_laboratory.menu_dispatch_to_carry"
READER_GROUP = "sol_laboratory.group_permission_subcontract_dispatch_read_all"


@tagged("post_install", "-at_install")
class TestDispatchReportAccess(DispatchCase):
    """The sample delivery staff read every dispatch, as the demo role grants, and carry Northern's received dispatch;
    the head attached the subcontractor's report to it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.grant(cls.courier, "subcontract_dispatch.read.all")

    def setUp(self):
        super().setUp()
        self.dispatch = self.receive_dispatch(self.outsource())
        self.dispatch.write({"report_file": "JVBERi0xLjQ=", "report_filename": "Northern report.pdf"})

    def visible_menus(self, person):
        visible = self.env["ir.ui.menu"].with_user(person.user_id)._visible_menu_ids()
        return {xml_id for xml_id in (*MANAGING_MENUS, CARRY_MENU) if self.env.ref(xml_id).id in visible}

    def test_sample_delivery_staff_read_the_dispatch_but_never_the_subcontractors_report(self):
        carried = self.as_person(self.dispatch, self.courier)

        self.assertEqual(carried.read(["code"])[0]["code"], self.dispatch.code)
        for field in ("report_file", "report_filename"):
            with self.assertRaises(AccessError):
                carried.read([field])

    def test_the_head_reads_the_subcontractors_report(self):
        read = self.as_person(self.dispatch, self.head).read(["report_filename"])

        self.assertEqual(read[0]["report_filename"], "Northern report.pdf")

    def test_sample_delivery_staff_see_only_the_dispatches_to_carry_menu(self):
        self.assertEqual(self.visible_menus(self.courier), {CARRY_MENU})

    def test_the_head_sees_the_dispatch_and_outsourcing_schedule_menus(self):
        self.assertEqual(self.visible_menus(self.head), {*MANAGING_MENUS, CARRY_MENU})

    def test_the_upgrade_takes_the_dispatch_menus_from_the_readers_of_dispatches(self):
        reader = self.env.ref(READER_GROUP)
        for xml_id in MANAGING_MENUS:
            self.env.ref(xml_id).write({"group_ids": [Command.link(persisted_id(reader))]})

        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.120.0")

        self.assertEqual(self.visible_menus(self.courier), {CARRY_MENU})
        self.assertEqual(self.visible_menus(self.head), {*MANAGING_MENUS, CARRY_MENU})
