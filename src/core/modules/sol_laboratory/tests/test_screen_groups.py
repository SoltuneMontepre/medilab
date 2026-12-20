from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_IR_ACTIONS_ACT_WINDOW,
    MODEL_PERMISSION,
    MODEL_TASK,
)
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_GROUP
from odoo.addons.sol_laboratory.services.record_id import persisted_ids

AUDIT_TRAIL = "audit-entries"
AUDIT_READ_GROUP = "sol_laboratory.group_permission_audit_entry_read_all"
# A screen opened from a button, with no menu and no groups.
AWAITING_TASKS = "awaiting-tasks"
SETTINGS_SCREENS = ("users", "companies", "apps", "user-device", "user-session", "iap-accounts")


@tagged("post_install", "-at_install")
class TestScreenGroups(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.staff = new_test_user(cls.env, login="screen_staff", groups="base.group_user,base.group_user_regular")
        cls.auditor = new_test_user(cls.env, login="screen_auditor", groups=f"base.group_user,{AUDIT_READ_GROUP}")
        cls.admin = new_test_user(cls.env, login="screen_admin", groups=f"base.group_user,{ADMINISTRATOR_GROUP}")

    def _load(self, user, action):
        self.authenticate(user.login, user.login)
        return self.make_jsonrpc_request("/web/action/load", {"action_id": action})

    @mute_logger("odoo.http")
    def test_screen_is_refused_by_its_address_outside_its_groups(self):
        with self.assertRaisesRegex(JsonRpcException, "AccessError"):
            self._load(self.staff, AUDIT_TRAIL)

    def test_screen_opens_for_its_groups(self):
        self.assertEqual(self._load(self.auditor, AUDIT_TRAIL)["res_model"], MODEL_AUDIT_ENTRY)

    def test_screen_without_groups_opens_for_everyone(self):
        self.assertEqual(self._load(self.staff, AWAITING_TASKS)["res_model"], MODEL_TASK)

    def test_breadcrumbs_of_a_refused_screen_show_no_name(self):
        self.authenticate(self.staff.login, self.staff.login)

        crumbs = self.make_jsonrpc_request("/web/action/load_breadcrumbs", {"actions": [{"action": AUDIT_TRAIL}]})

        self.assertEqual(list(crumbs[0]), ["error"])

    @mute_logger("odoo.http")
    def test_settings_screens_open_only_for_administrators(self):
        for screen in SETTINGS_SCREENS:
            with self.subTest(screen=screen):
                with self.assertRaisesRegex(JsonRpcException, "AccessError"):
                    self._load(self.staff, screen)
                self.assertTrue(self._load(self.admin, screen))

    def test_technical_features_count_only_in_developer_mode(self):
        action = self.env[MODEL_IR_ACTIONS_ACT_WINDOW].create(
            {
                "name": "Technical screen",
                "res_model": MODEL_TASK,
                "group_ids": [Command.set(persisted_ids(self.env.ref("base.group_no_one")))],
            }
        )

        with self.assertRaises(AccessError):
            action.with_user(self.staff)._check_group_access()
        action.with_user(self.staff)._check_group_access(debug=True)

    @mute_logger("odoo.http")
    def test_laboratory_and_master_data_screens_require_a_laboratory_permission(self):
        lab_user = new_test_user(
            self.env,
            login="screen_lab_user",
            groups="base.group_user,sol_laboratory.group_permission_test_request_read_all",
        )
        menus = self.env["ir.ui.menu"]
        gated_menus = {
            self.env.ref("sol_laboratory.menu_laboratory_root").id,
            self.env.ref("sol_laboratory.menu_master_data_root").id,
            self.env.ref("sol_laboratory.menu_reports_overview").id,
        }
        self.assertTrue(gated_menus.isdisjoint(menus.with_user(self.staff)._visible_menu_ids()))
        self.assertLessEqual(gated_menus, menus.with_user(lab_user)._visible_menu_ids())
        for screen in ("test-parameters", "change-requests"):
            with self.subTest(screen=screen):
                with self.assertRaisesRegex(JsonRpcException, "AccessError"):
                    self._load(self.staff, screen)
                self.assertTrue(self._load(lab_user, screen))

    def test_creating_or_editing_any_master_data_type_opens_the_master_data_app(self):
        menus = self.env["ir.ui.menu"].search(
            [("id", "child_of", self.env.ref("sol_laboratory.menu_master_data_root").id)]
        )
        own_menus = self.env["ir.model.data"].search(
            [("model", "=", "ir.ui.menu"), ("module", "=", "sol_laboratory"), ("res_id", "in", menus.ids)]
        )
        actions = [menu.action for menu in menus.browse(own_menus.mapped("res_id")) if menu.action]
        models = [
            action.res_model
            for action in self.env[MODEL_IR_ACTIONS_ACT_WINDOW].browse(
                [action.id for action in actions if action._name == MODEL_IR_ACTIONS_ACT_WINDOW]
            )
        ]
        permissions = self.env[MODEL_PERMISSION].search(
            [("document_model", "in", models), ("action", "in", ["create", "edit"]), ("scope", "=", "all")]
        )
        work = self.env.ref("sol_laboratory.group_laboratory_work")

        self.assertTrue(permissions)
        self.assertFalse(
            permissions.filtered(lambda permission: work not in permission.group_id.all_implied_ids).mapped("code")
        )
