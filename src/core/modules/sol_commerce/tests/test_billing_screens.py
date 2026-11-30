from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import JsonRpcException
from odoo.tools import mute_logger

from odoo.addons.sol_commerce.constants.models import (
    MODEL_ACCOUNT_MOVE,
    MODEL_ACCOUNT_PAYMENT,
    MODEL_PARAMETER_PRICE,
    MODEL_RECONCILIATION_DAY,
)
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_GROUP

INVOICES = "invoices"
RECONCILIATION_DAYS = "reconciliation-days"
PARAMETER_PRICES = "parameter-prices"
PARAMETER_PRICE_READ_GROUP = "sol_laboratory.group_permission_parameter_price_read_all"


@tagged("post_install", "-at_install")
class TestBillingScreens(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.administrator = new_test_user(
            cls.env, login="billing_admin", groups=f"base.group_user,{ADMINISTRATOR_GROUP}"
        )
        cls.salesperson = new_test_user(
            cls.env, login="billing_sales", groups="base.group_user,sales_team.group_sale_salesman"
        )
        cls.pricing = new_test_user(
            cls.env, login="billing_pricing", groups=f"base.group_user,{PARAMETER_PRICE_READ_GROUP}"
        )

    def _load(self, user, action):
        self.authenticate(user.login, user.login)
        return self.make_jsonrpc_request("/web/action/load", {"action_id": action})

    def test_administrator_opens_invoices_and_reconciliation(self):
        self.assertEqual(self._load(self.administrator, INVOICES)["res_model"], MODEL_ACCOUNT_MOVE)
        self.assertEqual(self._load(self.administrator, RECONCILIATION_DAYS)["res_model"], MODEL_RECONCILIATION_DAY)
        # The reconciliation list counts the payments of each day's transactions.
        self.assertTrue(self.env[MODEL_ACCOUNT_PAYMENT].with_user(self.administrator).has_access("read"))

    @mute_logger("odoo.http")
    def test_salesperson_is_refused_invoices_by_address(self):
        with self.assertRaisesRegex(JsonRpcException, "AccessError"):
            self._load(self.salesperson, INVOICES)

    @mute_logger("odoo.http")
    def test_price_screen_opens_only_with_its_read_permission(self):
        with self.assertRaisesRegex(JsonRpcException, "AccessError"):
            self._load(self.salesperson, PARAMETER_PRICES)
        self.assertEqual(self._load(self.pricing, PARAMETER_PRICES)["res_model"], MODEL_PARAMETER_PRICE)
