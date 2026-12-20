from odoo.fields import Command
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.assistant import STARTERS
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_STARTER
from odoo.addons.sol_laboratory.services.record_id import persisted_ids


@tagged("post_install", "-at_install")
class StarterTest(TransactionCase):
    def test_a_new_conversation_offers_the_first_active_starters_in_order(self):
        Starter = self.env[MODEL_ASSISTANT_STARTER]
        Starter.sudo().search([]).write({"active": False})
        made = Starter.sudo().create(
            [{"name": f"Starter {index}", "sequence": 100 - index} for index in range(STARTERS + 1)]
        )
        made[-1].active = False
        offered = Starter._offered()
        self.assertEqual(
            [item["text"] for item in offered], [f"Starter {index}" for index in range(STARTERS - 1, -1, -1)]
        )

    def test_every_internal_user_reads_the_starters(self):
        user = self.env["res.users"].create(
            {
                "name": "Reader",
                "login": "starter.reader",
                "group_ids": [Command.set(persisted_ids(self.env.ref("base.group_user")))],
            }
        )
        self.assertTrue(self.env[MODEL_ASSISTANT_STARTER].with_user(user)._offered())
