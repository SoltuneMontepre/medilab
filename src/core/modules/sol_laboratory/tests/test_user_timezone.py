import secrets
from datetime import datetime
from pathlib import Path

from odoo.fields import Command
from odoo.modules.module import load_script
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_RES_USERS
from odoo.addons.sol_laboratory.services.record_id import persisted_id

COMPANY_ZONE = "Asia/Ho_Chi_Minh"
POST_MIGRATE = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.70.0" / "post-migrate.py"
# 04:56 UTC is 11:56 AM in Ho Chi Minh City and 01:56 PM in Tokyo.
CREATED_AT = datetime(2026, 11, 30, 4, 56)


@tagged("post_install", "-at_install")
class TestUserTimezone(TransactionCase):
    """Times the server renders for a user, who signed up, was invited or has no time zone of their own."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.tz = COMPANY_ZONE
        cls.users = cls.env[MODEL_RES_USERS].with_context(no_reset_password=True, tz=False)
        cls.portal = cls.users.create(
            {
                "login": "hoa.portal",
                "name": "Pham Thi Hoa",
                "group_ids": [Command.set(cls.env.ref("base.group_portal").ids)],
            }
        )

    def rendered(self, user):
        # A request renders with the context its session took from the user at sign-in.
        env = self.env(user=user, context=user.with_user(user).context_get())
        return env["ir.qweb.field.datetime"].value_to_html(CREATED_AT, {})

    def test_a_new_portal_user_gets_the_company_time_zone(self):
        self.assertEqual(self.portal.tz, COMPANY_ZONE)

    def test_a_signed_up_user_gets_the_company_time_zone(self):
        user = self.users.sudo()._create_user_from_template(
            {"login": "binh.signup", "name": "Nguyen Van Binh", "password": secrets.token_urlsafe()}
        )

        self.assertEqual(self.users.browse(persisted_id(user)).tz, COMPANY_ZONE)

    def test_an_invited_contact_gets_the_company_time_zone(self):
        partner = (
            self.env["res.partner"].with_context(tz=False).create({"name": "Le Van Minh", "email": "minh@a.example"})
        )
        wizard = self.env["portal.wizard"].with_context(active_ids=partner.ids, tz=False).create({})

        wizard.user_ids.action_grant_access()

        self.assertEqual(partner.user_ids.tz, COMPANY_ZONE)

    def test_a_contact_keeps_the_time_zone_it_has(self):
        partner = self.env["res.partner"].create({"name": "Tanaka Hiro", "tz": "Asia/Tokyo"})

        user = self.users.create({"login": "hiro.portal", "partner_id": partner.id})

        self.assertEqual(user.tz, "Asia/Tokyo")

    def test_a_user_without_a_time_zone_reads_times_in_the_company_one(self):
        self.portal.tz = False

        self.assertIn("11:56 AM", self.rendered(self.portal))

    def test_a_user_reads_times_in_their_own_time_zone(self):
        self.portal.tz = "Asia/Tokyo"

        self.assertIn("01:56 PM", self.rendered(self.portal))

    def test_the_upgrade_gives_users_without_one_the_company_time_zone(self):
        tokyo = self.users.create({"login": "hiro.upgrade", "name": "Tanaka Hiro", "tz": "Asia/Tokyo"})
        self.portal.tz = False
        self.env.flush_all()

        load_script(str(POST_MIGRATE), "post_migrate").migrate(self.env.cr, "20.0.1.69.0")
        self.env.invalidate_all()

        self.assertEqual((self.portal.tz, tokyo.tz), (COMPANY_ZONE, "Asia/Tokyo"))
