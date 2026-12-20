from datetime import date, datetime
from pathlib import Path

from lxml import etree

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.modules.module import load_script
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_SAMPLE_TYPE,
    MODEL_TESTING_FIELD,
    MODEL_TESTING_METHOD,
)
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_REJECT,
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SNAPSHOT,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import (
    KIND_CERTIFICATE,
    KIND_SAMPLE_TYPE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    KIND_TESTING_FIELD,
    KIND_TESTING_METHOD,
)
from odoo.addons.sol_onboarding.constants.xml_ids import SCOPE_LINE_FORM_VIEW
from odoo.addons.sol_onboarding.models.onboarding.onboarding_staged_record_acceptance import LABORATORY_KEYS
from odoo.addons.sol_onboarding.services.adapters.base import Fetched, StagedValues
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase


@tagged("post_install", "-at_install")
class TestReview(OnboardingCase):
    def setUp(self):
        super().setUp()
        self.collection_run = self.env[MODEL_ONBOARDING_RUN].create({"requested_by_id": self.admin.id})
        self.records = self.env[MODEL_ONBOARDING_STAGED_RECORD]

    def stage(self, kind, **values):
        fetched = Fetched("https://lab.example/a", "html", b"<p>A</p>", datetime(2026, 10, 21, 8, 0, 0))
        snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(self.collection_run, self.source, fetched)
        item = StagedValues(kind, values.get("code") or values["name"], values, "vi_VN")
        return self.records._stage(snapshot, [item])

    def sample(self, name="Review sample xyz"):
        return self.stage(KIND_SAMPLE_TYPE, name=name)

    def form_fields(self, name):
        form = self.records.with_user(self.admin).get_views([(False, "form")])["views"]["form"]
        return [node for node in etree.fromstring(form["arch"]).iter("field") if node.get("name") == name]

    def test_editing_keeps_the_source_value(self):
        staged = self.sample()

        staged.with_user(self.admin).name = "Edited sample"

        self.assertEqual(staged.source_values, {"name": "Review sample xyz"})
        self.assertEqual(staged.edited_values, {"name": "Edited sample"})
        self.assertEqual(staged.name, "Edited sample")
        staged.with_user(self.admin).name = "Review sample xyz"
        self.assertFalse(staged.edited_values)

    def test_the_rejection_keeps_an_optional_reason_and_reopening_returns_it_to_review(self):
        staged = self.sample()
        staged.with_user(self.admin).action_reject("Duplicate")

        self.assertEqual((staged.state, staged.reject_reason), ("rejected", "Duplicate"))
        self.assertEqual(staged.reviewed_by_id, self.admin)
        self.assertTrue(staged.reviewed_at)

        staged.with_user(self.admin).action_reopen()

        self.assertEqual(
            (staged.state, staged.reject_reason, staged.reviewed_by_id, staged.reviewed_at),
            ("to_review", False, self.env["res.users"], False),
        )
        staged.with_user(self.admin).action_reject(False)
        self.assertEqual((staged.state, staged.reject_reason), ("rejected", False))

    def test_rejecting_many_at_once(self):
        first, second = self.sample("Review one xyz"), self.sample("Review two xyz")
        wizard = (
            self.env[MODEL_ONBOARDING_REJECT]
            .with_user(self.admin)
            .with_context(active_model=MODEL_ONBOARDING_STAGED_RECORD, active_ids=(first | second).ids)
            .create({"reason": "Not needed"})
        )
        self.assertEqual(wizard.staged_record_ids, first | second)

        wizard.action_confirm()

        self.assertEqual((first | second).mapped("state"), ["rejected", "rejected"])
        self.assertEqual((first | second).mapped("reject_reason"), ["Not needed", "Not needed"])

    def test_only_records_to_review_are_rejected(self):
        staged = self.sample()
        staged.state = "accepted"

        with self.assertRaises(UserError):
            staged.with_user(self.admin).action_reject(False)
        with self.assertRaises(UserError):
            staged.with_user(self.admin).action_reopen()
        self.assertEqual(staged.state, "accepted")

    def test_without_the_edit_permission_nothing_changes(self):
        staged = self.sample()

        with self.assertRaises(AccessError):
            staged.with_user(self.reader).action_reject("No")
        with self.assertRaises(AccessError):
            staged.with_user(self.reader).write({"edited_values": {"name": "X"}})
        with self.assertRaises(AccessError):
            staged.with_user(self.reader).name = "X"
        with self.assertRaises(AccessError):
            staged.with_user(self.reader).action_confirm_match()
        self.assertEqual((staged.state, staged.edited_values), ("to_review", False))

    def test_an_update_shows_current_and_new_values(self):
        field = self.env[MODEL_TESTING_FIELD].create({"code": "ZZREVIEW", "name": "Review field"})
        method = self.env[MODEL_TESTING_METHOD].create(
            {"field_id": field.id, "code": "TCVN 9990:2011", "name": "Old title"}
        )
        staged = self.stage(KIND_TESTING_METHOD, code="tcvn 9990:2011", name="New title", field_key="x")

        self.assertEqual((staged.record_id, staged.action), (method.id, "update"))
        self.assertEqual(staged.changes, "Name: Old title → New title")
        self.assertIn("Code: tcvn 9990:2011", staged.source_summary or "")
        self.assertIn("Name: New title", staged.source_summary or "")

        linked = self.stage(KIND_TESTING_METHOD, code="TCVN 9990:2011", name="Old title", field_key="x")
        self.assertFalse(linked.changes)

    def test_the_match_is_confirmed_or_set_by_hand(self):
        sample = self.env[MODEL_SAMPLE_TYPE].create({"name": "Review Match Sample"})
        staged = self.sample("review match sample xyz")
        self.assertTrue(staged.match_suggested)

        staged.with_user(self.admin).action_confirm_match()
        self.assertEqual((staged.record_id, staged.match_suggested), (sample.id, False))

        other = self.env[MODEL_SAMPLE_TYPE].create({"name": "Another sample"})
        staged.with_user(self.admin).match_ref = other
        self.assertEqual((staged.record_model, staged.record_id), (MODEL_SAMPLE_TYPE, other.id))
        with self.assertRaises(ValidationError):
            staged.with_user(self.admin).match_ref = self.env[MODEL_TESTING_FIELD].create(
                {"code": "ZZRV", "name": "RV"}
            )

    def test_a_match_set_with_an_edit_is_kept(self):
        sample = self.env[MODEL_SAMPLE_TYPE].create({"name": "Hand set target"})
        staged = self.sample("Review hand set xyz")
        self.assertFalse(staged.record_id)

        staged.with_user(self.admin).write(
            {"name": "Renamed hand set xyz", "match_ref": f"{MODEL_SAMPLE_TYPE},{sample.id}"}
        )

        self.assertEqual(
            (staged.record_model, staged.record_id, staged.match_suggested), (MODEL_SAMPLE_TYPE, sample.id, False)
        )
        self.assertEqual(staged.edited_values, {"name": "Renamed hand set xyz"})

    def test_the_record_model_must_be_the_model_of_the_kind(self):
        staged = self.sample()

        with self.assertRaises(ValidationError):
            staged.write({"record_model": "res.partner"})

    def test_a_deleted_match_is_no_match(self):
        sample = self.env[MODEL_SAMPLE_TYPE].create({"name": "Deleted Match Sample"})
        staged = self.sample("deleted match sample")
        self.assertEqual(staged.match_ref, sample)

        sample.sudo().unlink()
        staged.invalidate_recordset()

        self.assertFalse(staged.match_ref)
        self.assertFalse(staged.changes)
        self.assertEqual(staged.display_value, "deleted match sample")

    def test_editing_values_derives_the_action_again(self):
        field = self.env[MODEL_TESTING_FIELD].create({"code": "ZZREVACT", "name": "Action field"})
        self.env[MODEL_TESTING_METHOD].create({"field_id": field.id, "code": "TCVN 9991:2011", "name": "Old title"})
        staged = self.stage(KIND_TESTING_METHOD, code="TCVN 9991:2011", name="New title", field_key="x")
        self.assertEqual(staged.action, "update")

        staged.with_user(self.admin).name = "Old title"
        self.assertEqual(staged.action, "link")
        staged.with_user(self.admin).name = "Another title"
        self.assertEqual(staged.action, "update")

    def test_a_date_edit_round_trips(self):
        staged = self.stage(KIND_CERTIFICATE, code="ZZ CERT 1", issuing_body="BoA", valid_from="2025-01-01")

        staged.with_user(self.admin).valid_until = date(2027, 1, 1)

        self.assertEqual(staged.edited_values, {"valid_until": "2027-01-01"})
        self.assertEqual(staged.valid_until, date(2027, 1, 1))
        self.assertEqual(staged.valid_from, date(2025, 1, 1))
        staged.with_user(self.admin).valid_until = False
        self.assertFalse(staged.edited_values)

    def test_a_record_edit_is_stored_as_an_id(self):
        field = self.env[MODEL_TESTING_FIELD].create({"code": "ZZREVFLD", "name": "Edited field"})
        staged = self.stage(KIND_TESTING_METHOD, code="TCVN 9992:2011", name="Title", field_key="x")

        staged.with_user(self.admin).field_id = field

        self.assertEqual(staged.edited_values, {"field_id": field.id})
        staged.invalidate_recordset()
        self.assertEqual(staged.field_id, field)

    def test_two_fields_written_together_are_both_stored(self):
        staged = self.stage(KIND_CERTIFICATE, code="ZZ CERT 2", issuing_body="BoA")

        staged.with_user(self.admin).write({"issuing_body": "Other", "valid_until": date(2028, 2, 2)})

        self.assertEqual(staged.edited_values, {"issuing_body": "Other", "valid_until": "2028-02-02"})

    def test_saving_one_field_keeps_a_date_that_is_not_iso(self):
        staged = self.stage(KIND_CERTIFICATE, code="ZZ CERT 3", issuing_body="BoA", valid_from="15/01/2025")

        staged.with_user(self.admin).issuing_body = "Other"

        self.assertEqual(staged.edited_values, {"issuing_body": "Other"})
        self.assertEqual(staged._effective_values()["valid_from"], "15/01/2025")
        self.assertFalse(staged.valid_from)

    def test_the_views_load_without_the_sources(self):
        views = [(False, "list"), (False, "form")]
        for user in (self.admin, self.reader):
            for model in (MODEL_ONBOARDING_STAGED_RECORD, MODEL_ONBOARDING_RUN):
                arches = self.env[model].with_user(user).get_views(views)["views"]
                for view in arches.values():
                    self.assertNotIn("source_id", view["arch"])
                    self.assertNotIn("snapshot_ids", view["arch"])

    def test_the_form_shows_the_kind_key_and_action_read_only(self):
        for name in ("kind", "external_key", "action"):
            with self.subTest(field=name):
                self.assertEqual({node.get("readonly") for node in self.form_fields(name)}, {"1"})

    def test_the_form_shows_a_code_only_for_the_kinds_that_keep_one(self):
        (code,) = self.form_fields("code")

        shown = {kind for kind in LABORATORY_KEYS if not safe_eval(code.get("invisible"), {"kind": kind})}

        self.assertEqual(shown, {kind for kind, keys in LABORATORY_KEYS.items() if "code" in keys})

    def petrol(self, name="Petrol x"):
        """A staged sample type whose name only suggests the Laboratory sample type Petrol."""
        if not self.env[MODEL_SAMPLE_TYPE].search([("name", "=", "Petrol")]):
            self.env[MODEL_SAMPLE_TYPE].create({"name": "Petrol"})
        return self.sample(name)

    def line_of(self, sample_type):
        fetched = Fetched("https://lab.example/a", "html", b"<p>A</p>", datetime(2026, 10, 21, 8, 0, 0))
        snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(self.collection_run, self.source, fetched)
        values = {
            "method_key": "",
            "sample_type_key": sample_type.external_key,
            "test_vi": "",
            "test_name": "T",
            "limit": "",
        }
        item = StagedValues(KIND_SCOPE_LINE, f"line {sample_type.external_key}", values, "vi_VN")
        return self.records._stage(snapshot, [item])

    def test_a_suggested_match_says_how_similar_it_is(self):
        staged = self.petrol()

        self.assertTrue(staged.match_suggested)
        self.assertTrue(0 < staged.match_score < 1)
        self.assertEqual(staged.match_note, f'{round(staged.match_score * 100)}% similar to "Petrol"')

    def test_a_code_match_scores_one_and_says_nothing(self):
        field = self.env[MODEL_TESTING_FIELD].create({"code": "ZZSCORE", "name": "Score field"})
        self.env[MODEL_TESTING_METHOD].create({"field_id": field.id, "code": "TCVN 9991:2011", "name": "Score"})

        staged = self.stage(KIND_TESTING_METHOD, code="TCVN 9991:2011", name="Score", field_key="x")

        self.assertEqual((staged.match_score, staged.match_note, staged.match_suggested), (1.0, False, False))

    def test_matches_are_confirmed_in_bulk(self):
        staged = self.petrol() | self.petrol("Petrol yy")

        staged.with_user(self.admin).action_confirm_matches()

        self.assertEqual(staged.mapped("match_suggested"), [False, False])
        self.assertTrue(all(staged.mapped("record_id")))

    def test_matches_are_cleared_in_bulk(self):
        staged = self.petrol() | self.petrol("Petrol yy")

        staged.with_user(self.admin).action_clear_matches()

        self.assertEqual(
            [(record.match_suggested, record.record_id, record.action) for record in staged], [(False, 0, "create")] * 2
        )

    def test_scope_lines_confirm_and_clear_the_matches_of_their_needs(self):
        confirmed, cleared = self.petrol(), self.petrol("Petrol yy")

        self.line_of(confirmed).with_user(self.admin).action_confirm_matches()
        self.line_of(cleared).with_user(self.admin).action_clear_matches()

        self.assertEqual((confirmed.match_suggested, bool(confirmed.record_id)), (False, True))
        self.assertEqual((cleared.match_suggested, cleared.record_id, cleared.action), (False, 0, "create"))

    def test_records_not_to_review_keep_their_suggested_match(self):
        staged = self.petrol()
        staged.state = "rejected"

        staged.with_user(self.admin).action_confirm_matches()

        self.assertTrue(staged.match_suggested)

    def test_without_the_edit_permission_matches_stay_suggested(self):
        staged = self.petrol()

        with self.assertRaises(AccessError):
            staged.with_user(self.reader).action_confirm_matches()
        with self.assertRaises(AccessError):
            staged.with_user(self.reader).action_clear_matches()
        self.assertTrue(staged.match_suggested)

    def test_upgrading_scores_the_suggested_matches_staged_before(self):
        staged = self.petrol()
        staged.match_score = 0
        self.env.flush_all()

        script = Path(__file__).resolve().parents[1] / "migrations" / "20.0.1.1.0" / "post-migrate.py"
        load_script(str(script), "staged_scores_post").migrate(self.env.cr, "20.0.1.0.0")
        self.env.invalidate_all()

        self.assertTrue(0 < staged.match_score < 1)
        self.assertTrue(staged.match_suggested)

    def vilas_line(self):
        """A scope line staged as a BoA list stages one, with its certificate, field, method, material and parameter."""
        fetched = Fetched("https://lab.example/a", "html", b"<p>A</p>", datetime(2026, 10, 21, 8, 0, 0))
        snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(self.collection_run, self.source, fetched)
        certificate = (KIND_CERTIFICATE, "VILAS 9823")
        line = {
            "method_key": "VILAS 9823: ZZ 9823-1",
            "sample_type_key": "zz form water",
            "test_vi": "Xác định độ cứng",
            "test_name": "Determination of hardness",
            "limit": "0,5 mg/L",
        }
        items = [
            StagedValues(KIND_CERTIFICATE, certificate[1], {"code": certificate[1], "issuing_body": "BoA"}, "en_US"),
            StagedValues(KIND_TESTING_FIELD, "Hóa học", {"code": "", "name": "Chemistry ZZ form"}, "en_US"),
            StagedValues(
                KIND_TESTING_METHOD,
                line["method_key"],
                {"code": "ZZ 9823-1", "name": "Hardness", "field_key": "Hóa học"},
                "en_US",
                parent=certificate,
            ),
            StagedValues(KIND_SAMPLE_TYPE, "zz form water", {"name": "ZZ form water", "name_vi": "Nước ZZ"}, "en_US"),
            StagedValues(KIND_TEST_PARAMETER, "hardness zz", {"name": "Hardness ZZ", "name_vi": "Độ cứng ZZ"}, "en_US"),
            StagedValues(
                KIND_SCOPE_LINE,
                "VILAS 9823: ZZ 9823-1: ZZ form water: Determination of hardness",
                line,
                "en_US",
                parent=certificate,
                links=((KIND_TEST_PARAMETER, "hardness zz"),),
            ),
        ]
        staged = self.records._stage(snapshot, items)
        return staged.filtered(lambda record: record.kind == KIND_SCOPE_LINE)

    def test_scope_lines_open_in_their_review_form(self):
        line = self.vilas_line()

        views = line.parent_id.action_open_scope_lines()["views"]

        self.assertEqual(views[1], (self.env.ref(SCOPE_LINE_FORM_VIEW).id, "form"))

    def test_the_review_form_shows_the_row_of_the_list(self):
        line = self.vilas_line()

        self.assertEqual(
            (line.line_certificate, line.line_field, line.line_material_vi, line.line_test_vi),
            ("VILAS 9823", "Chemistry ZZ form", "Nước ZZ", "Xác định độ cứng"),
        )
        self.assertEqual(
            sorted(line.need_ids.mapped("kind")), [KIND_SAMPLE_TYPE, KIND_TEST_PARAMETER, KIND_TESTING_METHOD]
        )

    def test_a_record_with_nothing_to_settle_is_ready_to_accept(self):
        staged = self.sample()

        self.assertEqual((staged.attention, staged.attention_note, staged.proposal), ("ready", False, "Create new"))

    def test_a_suggested_match_waits_to_be_confirmed(self):
        staged = self.petrol()

        self.assertEqual((staged.attention, staged.attention_note), ("match", staged.match_note))
        self.assertEqual(staged.proposal, 'Update "Petrol"')
        staged.with_user(self.admin).action_confirm_match()
        self.assertEqual((staged.attention, staged.attention_note), ("ready", False))

    def test_a_refused_accept_needs_the_administrator(self):
        staged = self.sample()

        staged.error = "Sample Type Review sample xyz needs these values first: Code."

        self.assertEqual((staged.attention, staged.attention_note), ("input", staged.error))

    def test_an_incomplete_scope_line_needs_the_administrator(self):
        line = self.line_of(self.sample())

        self.assertFalse(line.scope_line_complete)
        self.assertEqual(line.attention, "input")

    def test_a_scope_line_waits_for_the_matches_of_what_it_needs(self):
        line = self.vilas_line()
        self.assertEqual(line.attention, "ready")

        line.parameter_record_ids.match_suggested = True
        self.assertEqual(line.attention, "match")
        line.parameter_record_ids.match_suggested = False
        sample_type = line.need_ids.filtered(lambda need: need.kind == KIND_SAMPLE_TYPE)
        sample_type.match_suggested = True
        self.assertEqual(line.attention, "match")
        sample_type.with_user(self.admin).action_confirm_match()
        self.assertEqual(line.attention, "ready")

    def test_a_record_no_longer_to_review_needs_nothing(self):
        staged = self.petrol()

        staged.with_user(self.admin).action_reject("Duplicate")

        self.assertEqual((staged.attention, staged.attention_note), (False, False))

    def test_the_groups_run_from_what_needs_the_administrator_to_what_is_ready(self):
        ready, match, refused = self.sample(), self.petrol(), self.sample("Refused sample xyz")
        refused.error = "Refused"
        self.env.flush_all()

        groups = self.records._read_group([("id", "in", (ready | match | refused).ids)], ["attention"])

        self.assertEqual([attention for (attention,) in groups], ["input", "match", "ready"])
