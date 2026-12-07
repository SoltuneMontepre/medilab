import hashlib
from datetime import datetime

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_GROUP,
    MODEL_SAMPLE_TYPE,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SNAPSHOT,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import (
    KIND_CERTIFICATE,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    KIND_TESTING_METHOD,
)
from odoo.addons.sol_onboarding.constants.xml_ids import SOURCES_GROUP
from odoo.addons.sol_onboarding.services.adapters.base import Fetched, StagedValues
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase

PAGE = "https://lab.example/a"
FETCHED_AT = datetime(2026, 10, 21, 8, 0, 0)


@tagged("post_install", "-at_install")
class TestStaging(OnboardingCase):
    def setUp(self):
        super().setUp()
        self.runs = self.env[MODEL_ONBOARDING_RUN]
        self.collection_run = self.runs.create({"requested_by_id": self.admin.id})
        self.snapshots = self.env[MODEL_ONBOARDING_SNAPSHOT]
        self.records = self.env[MODEL_ONBOARDING_STAGED_RECORD]

    def snapshot_of(self, run=None, body=b"<p>A</p>"):
        return self.snapshots._keep(run or self.collection_run, self.source, Fetched(PAGE, "html", body, FETCHED_AT))

    def method(self, code, name="pH", parent=None):
        return StagedValues(
            KIND_TESTING_METHOD, code, {"code": code, "name": name, "field_key": "chem"}, "vi_VN", parent=parent
        )

    def stage(self, *values, run=None):
        return self.records._stage(self.snapshot_of(run), values)

    def test_a_snapshot_keeps_the_bytes_with_address_time_and_checksum(self):
        snapshot = self.snapshot_of()

        self.assertEqual(bytes(snapshot.attachment_id.raw), b"<p>A</p>")
        self.assertEqual(snapshot.checksum, hashlib.sha256(b"<p>A</p>").hexdigest())
        self.assertEqual((snapshot.url, snapshot.fetched_at, snapshot.content_type), (PAGE, FETCHED_AT, "html"))
        self.assertEqual(
            (snapshot.attachment_id.res_model, snapshot.attachment_id.res_id), (snapshot._name, snapshot.id)
        )

    def test_the_checksum_ignores_key_order(self):
        self.assertEqual(self.records._checksum({"a": "1", "b": "2"}), self.records._checksum({"b": "2", "a": "1"}))

    def test_a_staged_record_starts_to_review_as_a_create(self):
        record = self.stage(self.method("TCVN 1"))

        self.assertEqual((record.state, record.action, record.lang), ("to_review", "create", "vi_VN"))
        self.assertEqual(record.source_values, {"code": "TCVN 1", "name": "pH", "field_key": "chem"})
        self.assertEqual(record.source_id, self.source)

    def test_values_are_cleaned_before_the_checksum(self):
        first = self.stage(self.method("TCVN 1", name="pH"))
        second = self.stage(self.method("TCVN 1", name="  pH\u00a0 "))

        self.assertTrue(first)
        self.assertFalse(second)

    def test_the_same_values_are_not_staged_twice(self):
        first = self.stage(self.method("TCVN 1"))
        self.assertFalse(self.stage(self.method("TCVN 1")))

        first.state = "accepted"
        self.assertFalse(self.stage(self.method("TCVN 1")))

    def test_changed_values_stage_an_update_and_supersede_the_older(self):
        old = self.stage(self.method("TCVN 6492:2011", name="pH"))
        new = self.stage(self.method("TCVN 6492:2011", name="Water quality — pH"))

        self.assertEqual((old.state, new.state), ("superseded", "to_review"))

    def test_changed_values_leave_an_accepted_record_as_it_is(self):
        old = self.stage(self.method("TCVN 1", name="pH"))
        old.state = "accepted"
        new = self.stage(self.method("TCVN 1", name="Water pH"))

        self.assertEqual((old.state, new.state), ("accepted", "to_review"))

    def test_a_rejected_record_is_not_staged_again_while_unchanged(self):
        rejected = self.stage(self.method("TCVN 1"))
        rejected.state = "rejected"

        self.assertFalse(self.stage(self.method("TCVN 1")))
        self.assertTrue(self.stage(self.method("TCVN 1", name="Other")))

    def test_a_child_names_its_parent(self):
        certificate = StagedValues(
            KIND_CERTIFICATE,
            "VILAS 999",
            {"code": "VILAS 999", "issuing_body": "BoA", "valid_from": "", "valid_until": ""},
            "vi_VN",
        )
        staged = self.stage(certificate, self.method("TCVN 1", parent=(KIND_CERTIFICATE, "VILAS 999")))

        self.assertEqual(staged[1].parent_id, staged[0])
        self.assertEqual(staged[0].child_ids, staged[1])

    def test_a_parent_from_an_earlier_run_is_found_when_this_run_has_none(self):
        certificate = StagedValues(KIND_CERTIFICATE, "VILAS 999", {"code": "VILAS 999"}, "vi_VN")
        earlier = self.stage(certificate)
        later = self.runs.create({"requested_by_id": self.admin.id})
        child = self.stage(self.method("TCVN 1", parent=(KIND_CERTIFICATE, "VILAS 999")), run=later)

        self.assertEqual(child.parent_id, earlier)

    def test_a_missing_parent_stays_empty(self):
        child = self.stage(self.method("TCVN 1", parent=(KIND_CERTIFICATE, "VILAS 404")))

        self.assertFalse(child.parent_id)

    def scope_line(self, limit):
        values = {
            "method_key": "TCVN 1",
            "sample_type_key": "water",
            "test_vi": "Xác định pH",
            "test_name": "Determination of pH",
            "limit": limit,
        }
        return StagedValues(KIND_SCOPE_LINE, "TCVN 1: Water: Determination of pH", values, "en_US")

    def test_changed_limit_supersedes_and_keeps_picks(self):
        group = self.env[MODEL_PARAMETER_GROUP].create({"name": "Staging group"})
        parameter = self.env[MODEL_TEST_PARAMETER].create(
            {"name": "Staging pH", "group_ids": [group.id], "main_group_id": group.id}
        )
        old = self.stage(self.scope_line("2 ~ 12"))
        old.extra_parameter_ids = parameter

        new = self.stage(self.scope_line("0 ~ 14"))

        self.assertEqual((old.state, new.state), ("superseded", "to_review"))
        self.assertEqual(new.extra_parameter_ids, parameter)
        # Its material's sample type is not staged, so it needs a sample type picked.
        self.assertFalse(new.scope_line_complete)
        new.extra_sample_type_ids = self.env[MODEL_SAMPLE_TYPE].create({"name": "Staging water"})
        self.assertTrue(new.scope_line_complete)

    def test_picks_of_every_superseded_line_are_kept(self):
        sample_types = self.env[MODEL_SAMPLE_TYPE].create([{"name": "Staging sea"}, {"name": "Staging river"}])
        rejected = self.stage(self.scope_line("2 ~ 12"))
        rejected.state = "rejected"
        other = self.stage(self.scope_line("3 ~ 11"))
        # The rejected line is reopened, so two lines of one key are to review.
        rejected.state = "to_review"
        rejected.extra_sample_type_ids = sample_types[0]
        other.extra_sample_type_ids = sample_types[1]

        new = self.stage(self.scope_line("0 ~ 14"))

        self.assertEqual(set((rejected | other).mapped("state")), {"superseded"})
        self.assertEqual(new.extra_sample_type_ids, sample_types)

    def test_links_name_the_parameters_of_a_line(self):
        parameter = StagedValues(KIND_TEST_PARAMETER, "ph", {"name": "pH", "name_vi": "pH"}, "en_US")
        line = self.scope_line("2 ~ 12")
        linked = StagedValues(line.kind, line.key, line.values, line.lang, links=((KIND_TEST_PARAMETER, "ph"),))

        # The line comes before the parameter it names.
        new_line, new_parameter = self.stage(linked, parameter)

        self.assertEqual(new_line.parameter_record_ids, new_parameter)

    def test_a_superseded_parameter_passes_its_unchanged_lines_to_the_new_one(self):
        line = self.scope_line("2 ~ 12")
        linked = StagedValues(line.kind, line.key, line.values, line.lang, links=((KIND_TEST_PARAMETER, "ph"),))
        old_line, old_parameter = self.stage(
            linked, StagedValues(KIND_TEST_PARAMETER, "ph", {"name": "pH", "name_vi": "pH"}, "en_US")
        )

        [new_parameter] = self.stage(
            linked, StagedValues(KIND_TEST_PARAMETER, "ph", {"name": "pH", "name_vi": "Độ pH"}, "en_US")
        )

        self.assertEqual((old_parameter.state, old_line.state), ("superseded", "to_review"))
        self.assertEqual(old_line.parameter_record_ids, new_parameter)
        self.assertEqual(old_line._live_parameter_records(), new_parameter)

    def test_a_line_keeps_the_note_of_its_suggestion(self):
        line = self.scope_line("2 ~ 12")
        noted = StagedValues(line.kind, line.key, line.values, line.lang, note="Labels of the limit")
        [staged] = self.stage(noted)
        self.assertEqual(staged.suggestion_note, "Labels of the limit")
        # Another note with the same values is no change at the source.
        renoted = StagedValues(line.kind, line.key, line.values, line.lang, note="Other")
        self.assertFalse(self.stage(renoted))

    def test_unchanged_rows_stage_nothing(self):
        rows = (self.method("TCVN 1"), self.scope_line("2 ~ 12"))
        self.assertEqual(len(self.stage(*rows)), 2)
        self.assertFalse(self.stage(*rows))

    def test_each_staged_record_shows_its_page_address_and_time(self):
        record = self.stage(self.method("TCVN 1"))

        shown = record.with_user(self.reader)
        self.assertEqual((shown.page_url, shown.page_fetched_at), (PAGE, FETCHED_AT))

    def test_administrator_cannot_read_the_source_of_a_staged_record(self):
        record = self.stage(self.method("TCVN 1"))

        with self.assertRaises(AccessError):
            record.with_user(self.admin).read(["source_id"])
        self.assertEqual(self.snapshots._fields["source_id"].groups, SOURCES_GROUP)

    def test_a_plain_internal_user_cannot_read_staged_records(self):
        record = self.stage(self.method("TCVN 1"))
        plain = new_test_user(self.env, login="onboarding_plain", groups="base.group_user")

        with self.assertRaises(AccessError):
            self.records.with_user(plain).search([])
        with self.assertRaises(AccessError):
            record.with_user(plain).read(["external_key"])
        self.assertEqual(record.with_user(self.reader).external_key, "TCVN 1")
