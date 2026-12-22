from datetime import date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

from odoo.fields import Domain
from odoo.tests import TransactionCase, tagged

from odoo.addons.sol_assistant.operations.machines import utc_time
from odoo.addons.sol_assistant.operations.orders import period_domain
from odoo.addons.sol_assistant.operations.planning_changes import free_instead
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.document_reads import list_domain, value_of
from odoo.addons.sol_assistant.services.gates.verify import RULE_BUTTON, Facts, broken_rules, checked
from odoo.addons.sol_assistant.services.language import ENGLISH, VIETNAMESE, language_of
from odoo.addons.sol_assistant.services.lookup import TELEX_TONE
from odoo.addons.sol_assistant.services.operations import OperationRefused, find_readable
from odoo.addons.sol_assistant.services.parts.amounts import figures
from odoo.addons.sol_assistant.services.parts.understand import names_a_record
from odoo.addons.sol_assistant.services.read_specs import BY_USER
from odoo.addons.sol_assistant.services.times import required_date, required_datetime
from odoo.addons.sol_laboratory.constants.models import MODEL_PERSON
from odoo.addons.sol_laboratory.services.record_id import persisted_id


@tagged("post_install", "-at_install")
class ServiceValuesTest(TransactionCase):
    """The values the operations take from what the person or a record gives, and the records they read."""

    def test_vietnamese_typed_without_marks_is_told_from_english(self):
        for text, language in (
            ("lam di: nhan viec xet duyet S00055 va S00056", VIETNAMESE),
            ("gia han deadline cua YC.26.12.0074 them 3 ngay", VIETNAMESE),
            ("Ban co hai viec den han hom nay", VIETNAMESE),
            ("Nhận việc S00055 giúp tôi", VIETNAMESE),
            ("Claim tasks S00055 and S00056 for me", ENGLISH),
            ("Extend the deadline of YC.26.12.0074 by 3 days", ENGLISH),
            ("I need to do it", ENGLISH),
            ("S00055 S00056", None),
        ):
            with self.subTest(text=text):
                self.assertEqual(language_of(text), language)

    def test_a_sentence_sending_the_person_to_a_card_button_breaks_a_rule(self):
        for sentence in ("Bạn click **Do it** để từ chối yêu cầu.", "Bấm Do it để gửi.", "Choose Do it to confirm."):
            with self.subTest(sentence=sentence):
                self.assertIn(RULE_BUTTON, broken_rules(sentence, Facts(request="")))
        for sentence in ("Bạn chọn ngày để thực hiện kiểm tra.", "I can't do it today."):
            with self.subTest(sentence=sentence):
                self.assertNotIn(RULE_BUTTON, broken_rules(sentence, Facts(request="")))

    def test_words_pointing_at_a_record_and_ways_of_paying_name_no_record(self):
        for text in ("đơn này", "Đơn hàng này", "báo giá này", "this order", "PayOS", "chuyển khoản", "của tôi"):
            with self.subTest(text=text):
                self.assertFalse(names_a_record(text))
        for text in ("S00136", "Phạm Thị Hoa", "mẫu nước", "Công ty TNHH Nước Uống Sạch"):
            with self.subTest(text=text):
                self.assertTrue(names_a_record(text))

    def test_a_lead_in_goes_with_the_lines_it_opens(self):
        facts = Facts(request="")

        self.assertEqual(
            checked("Đơn còn thiếu ngày.\nTôi cần bạn chọn:\n- Ngày nào?\n- Mấy giờ?", facts)[1], "Đơn còn thiếu ngày."
        )
        self.assertEqual(checked("Đơn có:\n- Một dòng.\n- Ngày nào?", facts)[1], "Đơn có:\n- Một dòng.")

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

    def test_a_list_of_my_department_keeps_its_records_and_needs_a_department(self):
        spec = SimpleNamespace(
            model="res.partner", status=None, date=None, mine=None, department="parent_id", related=(), flags=()
        )
        people = type(self.env[MODEL_PERSON])
        in_department = SimpleNamespace(department_id=SimpleNamespace(id=7))
        with patch.object(people, "_current", return_value=in_department):
            self.assertEqual(list_domain(self.env, spec, {"my_department": True}), Domain("parent_id", "=", 7))
        with (
            patch.object(people, "_current", return_value=SimpleNamespace(department_id=False)),
            self.assertRaises(OperationRefused),
        ):
            list_domain(self.env, spec, {"my_department": True})

    def test_a_time_kept_by_the_laboratory_is_read_in_utc(self):
        partner = self.env["res.partner"].create({"name": "Read with its time"})
        self.assertTrue(value_of(partner, "create_date", True).endswith("+00:00"))

    def test_a_kept_time_is_written_in_utc_and_a_later_day_by_its_date(self):
        self.assertEqual(utc_time("2026-12-10 08:30:00"), "2026-12-10T08:30:00+00:00")
        self.assertFalse(utc_time(False))
        later = datetime.now().replace(microsecond=0) + timedelta(days=3)
        spoken = spoken_time(self.env(context={**self.env.context, "lang": "en_US"}), later)
        self.assertIn(" at ", spoken)
        self.assertNotIn("today", spoken)
        self.assertNotIn("tomorrow", spoken)

    def test_an_amount_with_thousands_separators_is_a_figure(self):
        found = figures("2,000,000 VND", False)
        self.assertEqual([figure["text"] for figure in found], ["2,000,000 VND"])

    def test_a_period_between_two_days_takes_both_days_and_refuses_another_form(self):
        domain = period_domain(self.env, "create_date", {"date_from": "2026-12-01", "date_to": "2026-12-31"})
        self.assertNotEqual(domain, Domain.TRUE)
        with self.assertRaises(OperationRefused):
            period_domain(self.env, "create_date", {"date_from": "01/12/2026"})

    def test_a_taken_slot_offers_the_earliest_free_one_for_as_long(self):
        preview = {
            "message": "The machine is taken.",
            "start": "2026-12-10 08:00:00",
            "end": "2026-12-10 09:30:00",
            "earliest": "2026-12-11 08:00:00",
        }
        self.assertIn("The machine is taken.", free_instead(self.env, preview))
        self.assertIn("No free slot", free_instead(self.env, {**preview, "earliest": False}))
