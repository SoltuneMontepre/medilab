import json
from datetime import datetime
from types import SimpleNamespace
from typing import cast
from unittest.mock import patch

import requests

from odoo.tests import tagged
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_AUDIT_ENTRY,
    MODEL_PARAMETER_GROUP,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_SCHEDULED_JOB,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SNAPSHOT,
    MODEL_ONBOARDING_SOURCE,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import (
    AI_KEY_PARAMETER,
    CRAWL_JOB,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    STAGED_KEPT,
    STAGED_SUPERSEDED,
)
from odoo.addons.sol_onboarding.services.adapters.base import Fetched, StagedValues
from odoo.addons.sol_onboarding.services.parameter_ai import AiUnavailable, refine_parameters
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase

POST = "odoo.addons.sol_onboarding.services.parameter_ai.requests.post"
AI_MODULE = "odoo.addons.sol_onboarding.models.onboarding.onboarding_staged_record_ai"
BATCH_ROWS = f"{AI_MODULE}.AI_BATCH_ROWS"
CLOCK = f"{AI_MODULE}.monotonic"
KEY = "sk-ant-test-key-1234"
FREEZING = "Determination of freezing point"
HYDROCARBONS = "Hydrocarbon Types"
FILE = "annex-table.pdf"
PAGE = "https://lab.example/a"
REPLACED = "Replaced by the AI's suggestion."
# What the constraints fix for the request, written out here and not read from the code that makes it.
SYSTEM_PROMPT = (
    "You name the test parameters of rows from a Vietnamese laboratory's list of accredited tests. "
    "For each row, give the analytes or properties it measures, one parameter each, with an English and a Vietnamese "
    "name. Split a row that names several analytes. Use a name from the catalog when one means the same. "
    "Keep the rules' suggestion when it is right. Answer only with the rows you were given, by their key. "
    "Give a reason of one short sentence for each row."
)
ROWS_SCHEMA = {
    "type": "object",
    "properties": {
        "rows": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "key": {"type": "string"},
                    "parameters": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"name_en": {"type": "string"}, "name_vi": {"type": "string"}},
                            "required": ["name_en", "name_vi"],
                            "additionalProperties": False,
                        },
                    },
                    "reason": {"type": "string"},
                },
                "required": ["key", "parameters", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["rows"],
    "additionalProperties": False,
}


def recorded(name):
    with file_open(f"sol_onboarding/tests/pages/boa/{name}", "rb") as page:
        return page.read()


def message(rows=(), stop_reason="end_turn", status=200, text=None):
    """What the Messages API answers with: the rows as the text of the first content block."""
    body = {
        "stop_reason": stop_reason,
        "content": [{"type": "text", "text": json.dumps({"rows": list(rows)}) if text is None else text}],
    }
    return SimpleNamespace(status_code=status, json=lambda: body)


def named(*names):
    return [{"name_en": name_en, "name_vi": name_vi} for name_en, name_vi in names]


@tagged("post_install", "-at_install")
class TestParameterAi(OnboardingCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.boa = cls.env[MODEL_ONBOARDING_SOURCE].sudo().search([("adapter", "=", "boa")], order="id", limit=1)
        # A database that crawled BoA keeps what it staged from the source, which would stop the file staging it.
        cls.env[MODEL_ONBOARDING_STAGED_RECORD].sudo().search(
            [("source_id", "=", cls.boa.id), ("state", "in", STAGED_KEPT)]
        ).state = STAGED_SUPERSEDED

    def set_key(self):
        self.env["ir.config_parameter"].sudo().set_str(AI_KEY_PARAMETER, KEY)

    def post_with(self, side_effect):
        return self.startPatcher(patch(POST, side_effect=side_effect))

    def answering(self, answer):
        """Make the API answer each request by answer(row), the parameters of a row of it, or None to leave the row
        out. Returns the patched post, whose calls are the requests."""

        def post(_url, **kwargs):
            answers = ((row["key"], answer(row)) for row in self.rows_of(kwargs))
            return message(
                {"key": key, "parameters": parameters, "reason": "Named by the test"}
                for key, parameters in answers
                if parameters is not None
            )

        return self.post_with(post)

    def rows_of(self, request):
        return json.loads(request["json"]["messages"][0]["content"])["rows"]

    def sent_rows(self, post):
        return [row for call in post.call_args_list for row in self.rows_of(call.kwargs)]

    def collect(self):
        file = BinaryBytes(recorded(FILE), filename=FILE)
        run = self.env[MODEL_ONBOARDING_RUN].with_user(self.admin).create({"scope_file": file, "scope_filename": FILE})
        run.action_start()
        self.run_until_settled(CRAWL_JOB)
        return run.sudo()

    def lines(self, run, test_name):
        return run.staged_record_ids.filtered(
            lambda record: record.kind == "scope_line" and test_name in record.line_test_name
        )

    def staged_parameter(self, run, key):
        return run.staged_record_ids.filtered(
            lambda record: record.kind == "test_parameter" and record.external_key == key
        )

    def assert_rules_kept(self, run):
        lines = run.staged_record_ids.filtered(
            lambda record: record.kind == "scope_line" and record.parameter_record_ids
        )
        self.assertTrue(lines)
        self.assertEqual({line.suggested_by for line in lines}, {"rules"})
        self.assertEqual(set(lines.parameter_record_ids.mapped("suggested_by")), {"rules"})

    # Staging by hand, as a page of a run would.
    def stage(self, *values):
        run = self.env[MODEL_ONBOARDING_RUN].create({"requested_by_id": self.admin.id})
        fetched = Fetched(PAGE, "html", b"<p>A</p>", datetime(2026, 10, 21, 8, 0, 0))
        snapshot = self.env[MODEL_ONBOARDING_SNAPSHOT]._keep(run, self.source, fetched)
        return self.env[MODEL_ONBOARDING_STAGED_RECORD]._stage(snapshot, values)

    def parameter(self, name_en, name_vi):
        values = {"name": name_en, "name_vi": name_vi}
        return StagedValues(KIND_TEST_PARAMETER, name_en.lower(), values, "en_US", suggested_by="rules")

    def line(self, key, test_en, limit="", *parameters):
        values = {"method_key": "M", "sample_type_key": "", "test_vi": "", "test_name": test_en, "limit": limit}
        links = tuple((KIND_TEST_PARAMETER, name) for name in parameters)
        return StagedValues(KIND_SCOPE_LINE, key, values, "en_US", links=links, suggested_by="rules" if links else None)

    def refine(self, created):
        """Refine the scope lines among the records as the AI's item of their page does, and return its notes."""
        lines = created._ai_lines()
        return lines._apply_ai(*lines._ask_ai())

    def lab_parameter(self, name):
        group = self.env[MODEL_PARAMETER_GROUP].create({"name": f"{name} group"})
        return self.env[MODEL_TEST_PARAMETER].create({"name": name, "group_ids": group.ids, "main_group_id": group.id})

    def test_ai_names_replace_the_rules(self):
        self.set_key()
        self.lab_parameter("Octane number")
        post = self.answering(
            lambda row: named(("Freezing point", "Điểm kết tinh")) if row["test_en"] == FREEZING else None
        )

        run = self.collect()

        lines = self.lines(run, FREEZING)
        self.assertEqual(len(lines), 2)
        [parameter] = lines.parameter_record_ids
        self.assertEqual(
            (parameter.suggested_by, parameter.external_key, parameter.source_values),
            ("ai", "freezing point", {"name": "Freezing point", "name_vi": "Điểm kết tinh"}),
        )
        self.assertEqual(set(lines.mapped("suggested_by")), {"ai"})
        self.assertEqual(set(lines.mapped("suggestion_note")), {"AI: Named by the test"})
        self.assertIn("AI suggestions: 2 scope lines", run.log or "")
        self.assertNotIn(KEY, run.log or "")
        # Rows the AI left out keep the rules' suggestion.
        others = run.staged_record_ids.filtered(
            lambda record: record.kind == "scope_line" and bool(record.parameter_record_ids) and record not in lines
        )
        self.assertEqual({line.suggested_by for line in others}, {"rules"})
        # The whole request.
        request = post.call_args_list[0]
        self.assertEqual(request.args, ("https://api.anthropic.com/v1/messages",))
        self.assertEqual(
            request.kwargs["headers"],
            {
                "x-api-key": KEY,
                "anthropic-version": "2026-10-21",
                "anthropic-beta": "server-side-fallback-2026-07-01",
                "content-type": "application/json",
            },
        )
        self.assertEqual(request.kwargs["timeout"], 60)
        body = request.kwargs["json"]
        self.assertEqual(
            {name: value for name, value in body.items() if name != "messages"},
            {
                "model": "claude-opus-5-5",
                "max_tokens": 16000,
                "fallbacks": "default",
                "system": SYSTEM_PROMPT,
                "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": ROWS_SCHEMA}},
            },
        )
        [user_message] = body["messages"]
        self.assertEqual(user_message["role"], "user")
        sent = json.loads(user_message["content"])
        self.assertIn("Octane number", sent["catalog"])
        # The two methods of the row share one row, sent once with the key of a line and what the rules suggested.
        [row] = [row for row in self.sent_rows(post) if row["test_en"] == FREEZING]
        self.assertIn(row["key"], lines.mapped("external_key"))
        self.assertEqual(row["rules"], named(("Freezing point", "Nhiệt độ kết tinh")))

    def test_the_page_is_staged_before_the_ai_refines_it_in_an_item_of_its_own(self):
        self.set_key()
        post = self.answering(
            lambda row: named(("Freezing point", "Điểm kết tinh")) if row["test_en"] == FREEZING else None
        )
        job = self.env[MODEL_SCHEDULED_JOB]._by_key(CRAWL_JOB)
        file = BinaryBytes(recorded(FILE), filename=FILE)
        run = self.env[MODEL_ONBOARDING_RUN].with_user(self.admin).create({"scope_file": file, "scope_filename": FILE})
        run.action_start()
        run = run.sudo()

        job._run_batch()

        # The file's item staged its lines and queued the AI's; the AI is not asked in the batch that staged them.
        post.assert_not_called()
        [snapshot] = run.snapshot_ids
        ai_item = run._crawl_items().filtered(lambda item: item.item_key == f"{run.id}:ai:{snapshot.id}")
        self.assertEqual((ai_item.status, ai_item.payload), ("pending", {"ai": snapshot.id}))
        self.assertEqual(run.state, "running")
        self.assertEqual({line.suggested_by for line in self.lines(run, FREEZING)}, {"rules"})

        self.run_until_settled(CRAWL_JOB)

        self.assertEqual((ai_item.status, run.state), ("done", "done"))
        self.assertTrue(post.called)
        self.assertEqual({line.suggested_by for line in self.lines(run, FREEZING)}, {"ai"})
        self.assertIn("AI suggestions: 2 scope lines", run.log or "")
        self.assertNotIn(f"fetched ai:{snapshot.id}", run.log or "")

    def test_a_run_cancelled_before_the_ai_answers_sends_nothing(self):
        self.set_key()
        post = self.post_with(AssertionError("a cancelled run sends nothing"))
        file = BinaryBytes(recorded(FILE), filename=FILE)
        run = self.env[MODEL_ONBOARDING_RUN].with_user(self.admin).create({"scope_file": file, "scope_filename": FILE})
        run.action_start()
        self.env[MODEL_SCHEDULED_JOB]._by_key(CRAWL_JOB)._run_batch()

        run.action_cancel()
        self.run_until_settled(CRAWL_JOB)

        post.assert_not_called()
        self.assertEqual(run.sudo()._crawl_items().mapped("status"), ["done", "cancelled"])
        self.assert_rules_kept(run.sudo())

    def test_no_key_no_call(self):
        post = self.post_with(AssertionError("no key, no call"))
        self.assertFalse(self.env["ir.config_parameter"].sudo().get_str(AI_KEY_PARAMETER))

        run = self.collect()

        post.assert_not_called()
        self.assert_rules_kept(run)
        self.assertNotIn("AI suggestions", run.log or "")
        self.assertFalse(run._crawl_items().filtered(lambda item: ":ai:" in (item.item_key or "")))

    def test_timeout_keeps_the_rules(self):
        self.set_key()
        post = self.post_with(requests.Timeout(f"timed out, sent {KEY}"))

        run = self.collect()

        self.assertEqual(run.state, "done")
        self.assertEqual(post.call_count, 1)
        self.assert_rules_kept(run)
        self.assertIn("AI suggestions unavailable", run.log or "")
        self.assertNotIn(KEY, run.log or "")
        items = run._crawl_items()
        self.assertNotIn(KEY, " ".join(f"{item.payload} {item.last_error}" for item in items))

    def test_refusal_keeps_the_rules(self):
        self.set_key()
        self.post_with(lambda *_args, **_kwargs: message(stop_reason="refusal"))

        run = self.collect()

        self.assertEqual(run.state, "done")
        self.assert_rules_kept(run)
        self.assertIn("AI suggestions unavailable", run.log or "")

    def test_unknown_or_missing_keys_keep_the_rules(self):
        self.set_key()

        def post(_url, **kwargs):
            """Answers a row it was not given and the hydrocarbon rows, and leaves the freezing point rows out."""
            return message(
                [
                    {"key": "no such row", "parameters": named(("Phantom", "Ảo"))},
                    *(
                        {"key": row["key"], "parameters": named(("Aromatics", "Chất thơm"))}
                        for row in self.rows_of(kwargs)
                        if HYDROCARBONS in row["test_en"]
                    ),
                ]
            )

        self.post_with(post)

        run = self.collect()

        freezing = self.lines(run, FREEZING)
        self.assertEqual(set(freezing.mapped("suggested_by")), {"rules"})
        self.assertEqual(set(freezing.parameter_record_ids.mapped("suggested_by")), {"rules"})
        self.assertEqual(set(self.lines(run, HYDROCARBONS).mapped("suggested_by")), {"ai"})
        keys = run.staged_record_ids.filtered(lambda record: record.kind == "test_parameter").mapped("external_key")
        self.assertIn("aromatics", keys)
        self.assertNotIn("phantom", keys)

    def test_unchanged_list_is_not_sent_again(self):
        self.set_key()
        post = self.answering(
            lambda row: named(("Freezing point", "Điểm kết tinh")) if row["test_en"] == FREEZING else None
        )
        self.collect()
        self.assertTrue(post.called)
        post.reset_mock()

        again = self.collect()

        self.assertEqual((again.state, again.staged_count), ("done", 0))
        post.assert_not_called()

    def test_rows_are_sent_in_batches_once_each(self):
        self.set_key()
        post = self.answering(lambda _row: None)

        with patch(BATCH_ROWS, 5):
            run = self.collect()

        lines = run.staged_record_ids.filtered(lambda record: record.kind == "scope_line")
        rows = {(cast("dict", line.source_values)["test_vi"], line.line_test_name, line.line_limit) for line in lines}
        sent = self.sent_rows(post)
        self.assertGreater(post.call_count, 1)
        self.assertLessEqual(max(len(self.rows_of(call.kwargs)) for call in post.call_args_list), 5)
        self.assertEqual(len(sent), len(rows))
        self.assertEqual({(row["test_vi"], row["test_en"], row["limit"]) for row in sent}, rows)
        self.assertLessEqual({row["key"] for row in sent}, set(lines.mapped("external_key")))

    def test_the_key_is_masked_in_the_audit_trail(self):
        settings = self.env[MODEL_RES_CONFIG_SETTINGS]
        settings.create({"onboarding_ai_api_key": KEY}).set_values()
        parameter = self.env["ir.config_parameter"].sudo().search([("key", "=", AI_KEY_PARAMETER)])
        settings.create({"onboarding_ai_api_key": "sk-ant-rotated-key-5678"}).set_values()
        settings.create({"onboarding_ai_api_key": False}).set_values()

        entries = (
            self.env[MODEL_AUDIT_ENTRY]
            .sudo()
            .search([("document_model", "=", "ir.config_parameter"), ("document_id", "=", parameter.id)])
        )

        values = [value for change in entries.change_ids for value in (change.old_value, change.new_value)]
        self.assertIn("***", values)
        self.assertFalse([value for value in values if isinstance(value, str) and "sk-ant" in value])
        self.assertEqual(set(entries.mapped("note")), {AI_KEY_PARAMETER})

    def test_a_line_that_supersedes_another_keeps_its_picks_and_is_not_sent(self):
        self.set_key()
        picked = self.lab_parameter("Picked parameter")
        [old] = self.stage(self.parameter("Alpha", "A"), self.line("K1", "Test one", "1", "alpha")).filtered(
            lambda record: record.kind == "scope_line"
        )
        old.extra_parameter_ids = picked
        post = self.answering(lambda _row: named(("Gamma", "Gam")))

        created = self.stage(self.line("K1", "Test one", "2", "alpha"), self.line("K3", "Test three", "", "alpha"))
        notes = self.refine(created)

        [carrying] = created.filtered(lambda record: record.external_key == "K1")
        self.assertEqual(old.state, "superseded")
        self.assertEqual((carrying.extra_parameter_ids, carrying.suggested_by), (picked, "rules"))
        self.assertEqual([row["key"] for row in self.sent_rows(post)], ["K3"])
        self.assertEqual(notes, {"ai_lines": 1})

    def test_a_parameter_the_ai_replaced_is_rejected_and_not_staged_again(self):
        self.set_key()
        post = self.answering(
            lambda row: named(("Crystallisation point", "Điểm kết tinh")) if row["test_en"] == FREEZING else None
        )

        run = self.collect()

        [replaced] = self.staged_parameter(run, "freezing point")
        self.assertEqual(
            (replaced.state, replaced.reject_reason, replaced.suggested_by), ("rejected", REPLACED, "rules")
        )
        [replacing] = self.staged_parameter(run, "crystallisation point")
        self.assertEqual((replacing.state, replacing.suggested_by), ("to_review", "ai"))
        self.assertEqual(self.lines(run, FREEZING).parameter_record_ids, replacing)
        post.reset_mock()
        again = self.collect()
        self.assertEqual(again.staged_count, 0)
        post.assert_not_called()

    def test_a_rules_parameter_another_line_names_is_kept(self):
        self.set_key()
        created = self.stage(
            self.parameter("Solo", "Riêng"),
            self.parameter("Shared", "Chung"),
            self.line("K1", "Test one", "", "solo"),
            self.line("K2", "Test two", "", "shared"),
            self.line("K3", "Test three", "", "shared"),
        )
        self.answering(lambda row: named(("Gamma", "Gam")) if row["key"] in ("K1", "K2") else None)

        self.refine(created)

        solo, shared = (created.filtered(lambda record: record.external_key == key) for key in ("solo", "shared"))
        self.assertEqual((solo.state, solo.reject_reason), ("rejected", REPLACED))
        self.assertEqual((shared.state, shared.suggested_by), ("to_review", "rules"))

    def test_a_parameter_only_refined_lines_name_takes_the_ai_names_and_is_matched_again(self):
        self.set_key()
        lab = self.lab_parameter("Zyxwv parameter")
        created = self.stage(
            self.parameter("Zyxwv parameter", "Tham số"), self.line("K1", "Test one", "", "zyxwv parameter")
        )
        [staged] = created.filtered(lambda record: record.kind == "test_parameter")
        self.assertEqual(staged.record_id, lab.id)
        staged.write({"record_model": False, "record_id": 0})
        self.answering(lambda _row: named(("ZYXWV PARAMETER", "Thông số")))

        self.refine(created)

        self.assertEqual((staged.suggested_by, staged.state), ("ai", "to_review"))
        self.assertEqual(staged.source_values, {"name": "ZYXWV PARAMETER", "name_vi": "Thông số"})
        self.assertEqual((staged.record_model, staged.record_id), (lab._name, lab.id))

    def test_a_parameter_other_lines_name_is_not_overwritten_and_the_ais_is_staged_beside_it(self):
        self.set_key()
        created = self.stage(
            self.parameter("Alpha", "A"),
            self.line("K1", "Test one", "", "alpha"),
            self.line("K2", "Test two", "", "alpha"),
        )
        [rules] = created.filtered(lambda record: record.kind == "test_parameter")
        first, second = created.filtered(lambda record: record.kind == "scope_line").sorted("external_key")
        self.answering(lambda row: named(("Alpha", "Anpha")) if row["key"] == "K1" else None)

        self.refine(created)

        self.assertEqual(
            (rules.source_values, rules.suggested_by, rules.state),
            ({"name": "Alpha", "name_vi": "A"}, "rules", "to_review"),
        )
        self.assertEqual((second.parameter_record_ids, second.suggested_by), (rules, "rules"))
        [beside] = first.parameter_record_ids
        self.assertNotEqual(beside, rules)
        self.assertEqual(
            (beside.external_key, beside.suggested_by, beside.state, beside.source_values),
            ("alpha", "ai", "to_review", {"name": "Alpha", "name_vi": "Anpha"}),
        )
        self.assertEqual(first.suggested_by, "ai")

    def test_the_ai_gets_a_limited_time_for_a_page(self):
        self.set_key()
        now = [0.0]

        def slow(_url, **kwargs):
            now[0] += 50
            return message({"key": row["key"], "parameters": named(("Alpha", "A"))} for row in self.rows_of(kwargs))

        post = self.post_with(slow)

        with patch(BATCH_ROWS, 2), patch(CLOCK, side_effect=lambda: now[0]):
            run = self.collect()

        # The first batch starts at once, the second at 50 s with 40 s left to wait, and the third finds 100 s of the
        # 90 s spent.
        self.assertEqual([call.kwargs["timeout"] for call in post.call_args_list], [60, 40])
        sent = {row["test_en"] for row in self.sent_rows(post)}
        lines = run.staged_record_ids.filtered(lambda record: record.kind == "scope_line")
        self.assertEqual({line.suggested_by for line in lines if line.line_test_name in sent}, {"ai"})
        unsent = lines.filtered(lambda line: line.line_test_name not in sent and bool(line.parameter_record_ids))
        self.assertTrue(unsent)
        self.assertEqual({line.suggested_by for line in unsent}, {"rules"})
        log = run.log or ""
        self.assertIn("AI suggestions: ", log)
        self.assertIn("AI suggestions unavailable: time limit", log)

    def test_an_answer_that_cannot_be_applied_keeps_the_rules(self):
        self.set_key()
        self.answering(lambda row: named((f"Name of {row['key'][-12:]}", "Tên")))
        model = type(self.env[MODEL_ONBOARDING_STAGED_RECORD])
        original, calls = model._ai_parameter, []

        def failing(this, *args, **kwargs):
            calls.append(this.id)
            if len(calls) > 1:
                raise ValueError(f"cannot apply, sent {KEY}")
            return original(this, *args, **kwargs)

        with patch.object(model, "_ai_parameter", failing), self.assertLogs(AI_MODULE, "WARNING"):
            run = self.collect()

        self.assertEqual(run.state, "done")
        self.assertGreater(len(calls), 1)
        self.assert_rules_kept(run)
        # What the first row staged is undone with the rest of its batch.
        self.assertFalse(run.staged_record_ids.filtered(lambda record: record.suggested_by == "ai"))
        log = run.log or ""
        self.assertIn("AI suggestions unavailable: answer not applied", log)
        self.assertNotIn(KEY, log)
        self.assertNotIn("cannot apply", log)

    def test_an_unusable_answer_raises(self):
        rows = [{"key": "a", "test_vi": "", "test_en": "pH", "limit": "", "rules": []}]
        answers = {
            "an HTTP error": message(status=401),
            "a refusal": message(stop_reason="refusal"),
            "text that is not JSON": message(text="I cannot say"),
            "JSON of another shape": message(text=json.dumps({"rows": "none"})),
            "a parameter without a name": message(text=json.dumps({"rows": [{"key": "a", "parameters": [{}]}]})),
        }
        for label, answer in answers.items():
            with self.subTest(label), patch(POST, return_value=answer), self.assertRaises(AiUnavailable) as raised:
                refine_parameters(KEY, rows, [])
            self.assertNotIn(KEY, str(raised.exception))

    def test_an_answer_names_each_row(self):
        rows = [{"key": "a", "test_vi": "", "test_en": "pH", "limit": "", "rules": []}]
        answer = message(
            [
                {
                    "key": "a",
                    "parameters": named(("pH", "Độ pH"), ("", "Nhiệt độ"), ("", "")),
                    "reason": " Two  analytes ",
                }
            ]
        )

        with patch(POST, return_value=answer):
            result = refine_parameters(KEY, rows, [])

        self.assertEqual(
            {key: [(name.name_en, name.name_vi) for name in answer.parameters] for key, answer in result.items()},
            {"a": [("pH", "Độ pH"), ("Nhiệt độ", "Nhiệt độ")]},
        )
        self.assertEqual(result["a"].reason, "Two analytes")

    def test_a_long_reason_is_cut(self):
        rows = [{"key": "a", "test_vi": "", "test_en": "pH", "limit": "", "rules": []}]
        answer = message([{"key": "a", "parameters": named(("pH", "pH")), "reason": "x" * 300}])

        with patch(POST, return_value=answer):
            self.assertEqual(len(refine_parameters(KEY, rows, [])["a"].reason), 200)

    def test_settings_keep_the_key(self):
        self.env[MODEL_RES_CONFIG_SETTINGS].create({"onboarding_ai_api_key": KEY}).set_values()

        self.assertEqual(self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("onboarding_ai_api_key"), KEY)
        self.assertEqual(self.env["ir.config_parameter"].sudo().get_str(AI_KEY_PARAMETER), KEY)
