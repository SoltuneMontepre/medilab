from datetime import date, datetime
from types import SimpleNamespace

from odoo.fields import Domain
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.services.document_reads import list_domain
from odoo.addons.sol_assistant.services.lookup import TELEX_TONE
from odoo.addons.sol_assistant.services.operations import OperationRefused, find_readable
from odoo.addons.sol_assistant.services.read_specs import BY_USER
from odoo.addons.sol_assistant.services.times import required_date, required_datetime
from odoo.addons.sol_laboratory.services.record_id import persisted_id


@tagged("post_install", "-at_install")
class ServiceValuesTest(TransactionCase):
    """The values the operations take from what the person or a record gives, and the records they read."""

    def test_a_date_is_required_as_yyyy_mm_dd(self):
        self.assertEqual(required_date("2026-12-10"), date(2026, 12, 10))
        for missing in (None, False, ""):
            with self.subTest(value=missing), self.assertRaises(ValueError):
                required_date(missing)
        with self.assertRaises(ValueError):
            required_date("10/12/2026")

    def test_a_date_and_time_is_required(self):
        self.assertEqual(required_datetime("2026-12-10 08:30:00"), datetime(2026, 12, 10, 8, 30))
        for missing in (None, False, ""):
            with self.subTest(value=missing), self.assertRaises(ValueError):
                required_datetime(missing)

    def test_a_record_is_found_only_among_those_the_person_reads(self):
        partner = self.env["res.partner"].create({"name": "Read by the person"})
        partner_id = persisted_id(partner)
        self.assertEqual(find_readable(self.env, "res.partner", partner_id), partner)
        partner.unlink()
        with self.assertRaises(OperationRefused):
            find_readable(self.env, "res.partner", partner_id)

    def test_a_telex_tone_is_a_key_after_a_vowel_or_at_the_end_of_a_word(self):
        self.assertEqual(TELEX_TONE.findall("thuys"), ["s"])
        self.assertEqual(TELEX_TONE.findall("vietj"), ["j"])
        self.assertEqual(TELEX_TONE.findall("sang"), [])

    def test_a_list_of_mine_keeps_the_records_of_the_person(self):
        spec = SimpleNamespace(
            model="res.partner",
            status=None,
            date=None,
            mine=("user_id", BY_USER),
            department=None,
            related=(),
            flags=(),
        )
        self.assertEqual(list_domain(self.env, spec, {}), Domain.TRUE)
        self.assertEqual(list_domain(self.env, spec, {"mine": True}), Domain("user_id", "=", self.env.uid))
