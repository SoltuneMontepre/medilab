from odoo.fields import Command
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_laboratory.constants.models import MODEL_AUDIT_ENTRY, MODEL_CALENDAR_EVENT
from odoo.addons.sol_laboratory.tests.assertions import assert_instance

ENGLISH = "en_US"
VIETNAMESE = "vi_VN"


@tagged("post_install", "-at_install")
class TestAuditChangeText(TransactionCase):
    """Each reader reads a change's values in their language, format and time zone, as they were kept (SH-05, SH-08)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang(VIETNAMESE)
        cls.entry = (
            cls.env[MODEL_AUDIT_ENTRY]
            .sudo()
            .create(
                {
                    "action": "edit",
                    "source": "screen",
                    "document_model": MODEL_CALENDAR_EVENT,
                    "document_id": 1,
                    "change_ids": [
                        Command.create({"field_name": name, "old_value": old, "new_value": new})
                        for name, old, new in (
                            ("show_as", "free", "busy"),
                            ("allday", "False", "True"),
                            ("start", None, "2026-12-03 01:00:00"),
                            ("partner_ids", "An (#2)", "An (#2), Binh, Co (#3)"),
                            ("description", None, "***"),
                        )
                    ],
                }
            )
        )

    def texts(self, lang, tz="Asia/Ho_Chi_Minh"):
        changes = self.entry.change_ids.with_context(lang=lang, tz=tz)
        return {change.field_name: (change.old_text, change.new_text) for change in changes}

    def test_values_read_in_the_readers_language_and_time_zone(self):
        vietnamese = self.texts(VIETNAMESE)
        english = self.texts(ENGLISH)

        self.assertEqual(vietnamese["show_as"][1], "Bận")
        self.assertEqual(english["show_as"], ("Available", "Busy"))
        self.assertEqual(vietnamese["allday"], ("Không", "Có"))
        self.assertEqual(english["allday"], ("No", "Yes"))
        self.assertFalse(english["start"][0])
        start = assert_instance(english["start"][1], str)
        self.assertIn("8:00", start)
        self.assertNotIn("2026-12-03", start)
        self.assertNotEqual(vietnamese["start"][1], english["start"][1])

    def test_a_record_reads_by_its_name_and_a_masked_value_stays_masked(self):
        english = self.texts(ENGLISH)

        self.assertEqual(english["partner_ids"], ("An", "An, Binh, Co"))
        self.assertEqual(english["description"], (False, "***"))

    def test_the_change_names_its_values_as_the_reader_reads_them(self):
        change = self.entry.change_ids.filtered(lambda change: change.field_name == "allday")

        self.assertTrue(assert_instance(change.with_context(lang=ENGLISH).display_name, str).endswith(": No → Yes"))
