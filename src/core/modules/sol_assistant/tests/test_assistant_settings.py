from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.guide import PROFILE_TESTER
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_ROLE
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON, ADMINISTRATOR_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestAssistantSettings(TransactionCase):
    def test_limits_remain_editable_without_storing_columns_on_person(self):
        person = reference_as(self.env[MODEL_PERSON], ADMINISTRATOR_PERSON)
        self.assertFalse(person._fields["assistant_own_limit"].store)
        self.assertFalse(person._fields["assistant_daily_tokens"].store)

        person.write({"assistant_own_limit": True, "assistant_daily_tokens": 650})
        person.invalidate_recordset()
        self.assertTrue(person.assistant_own_limit)
        self.assertEqual(person.assistant_daily_tokens, 650)
        person.assistant_daily_tokens = 0
        person.invalidate_recordset()
        self.assertTrue(person.assistant_own_limit)
        self.assertEqual(person.assistant_daily_tokens, 0)

    def test_profile_remains_editable_without_storing_a_column_on_role(self):
        role = reference_as(self.env[MODEL_ROLE], ADMINISTRATOR_ROLE)
        self.assertFalse(role._fields["assistant_profile"].store)

        role.assistant_profile = PROFILE_TESTER
        role.invalidate_recordset()
        self.assertEqual(role._assistant_profile(), PROFILE_TESTER)
        role.assistant_profile = False
        role.invalidate_recordset()
        self.assertFalse(role.assistant_profile)
