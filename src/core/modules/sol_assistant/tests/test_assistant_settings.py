from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.constants.guide import PROFILE_TESTER
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_PERSON_LIMIT, MODEL_ASSISTANT_ROLE_PROFILE
from odoo.addons.sol_assistant.services import limits
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON, MODEL_ROLE
from odoo.addons.sol_laboratory.constants.xml_ids import ADMINISTRATOR_PERSON, ADMINISTRATOR_ROLE
from odoo.addons.sol_laboratory.services.model_lookup import reference_as


@tagged("post_install", "-at_install")
class TestAssistantSettings(TransactionCase):
    def test_a_persons_limit_is_kept_in_the_assistants_table(self):
        person = reference_as(self.env[MODEL_PERSON], ADMINISTRATOR_PERSON)
        self.assertFalse(person._fields["assistant_own_limit"].store)
        self.assertFalse(person._fields["assistant_daily_tokens"].store)

        person.write({"assistant_own_limit": True, "assistant_daily_tokens": 650})
        person.invalidate_recordset()
        self.assertTrue(person.assistant_own_limit)
        self.assertEqual(person.assistant_daily_tokens, 650)
        kept = self.env[MODEL_ASSISTANT_PERSON_LIMIT].search([("person_id", "=", person.id)])
        self.assertEqual((len(kept), kept.own_limit, kept.daily_tokens), (1, True, 650))
        self.assertEqual(limits.daily_limits(self.env(user=person.user_id)).person, 650)

    def test_a_limit_turned_off_stays_off(self):
        person = reference_as(self.env[MODEL_PERSON], ADMINISTRATOR_PERSON)
        person.write({"assistant_own_limit": True, "assistant_daily_tokens": 650})
        person.assistant_daily_tokens = 0
        person.invalidate_recordset()
        self.assertTrue(person.assistant_own_limit)
        self.assertEqual(person.assistant_daily_tokens, 0)
        self.assertEqual(limits.daily_limits(self.env(user=person.user_id)).person, 0)

    def test_a_roles_profile_is_kept_in_the_assistants_table(self):
        role = reference_as(self.env[MODEL_ROLE], ADMINISTRATOR_ROLE)
        self.assertFalse(role._fields["assistant_profile"].store)

        role.assistant_profile = PROFILE_TESTER
        role.invalidate_recordset()
        self.assertEqual(role._assistant_profile(), PROFILE_TESTER)
        kept = self.env[MODEL_ASSISTANT_ROLE_PROFILE].search([("role_id", "=", role.id)])
        self.assertEqual(kept.profile, PROFILE_TESTER)
        role.assistant_profile = False
        role.invalidate_recordset()
        self.assertFalse(role.assistant_profile)
