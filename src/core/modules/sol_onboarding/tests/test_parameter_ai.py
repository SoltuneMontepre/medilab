import json
from types import SimpleNamespace
from unittest.mock import patch

import requests

from odoo.tests import tagged
from odoo.tools import file_open
from odoo.tools.binary import BinaryBytes

from odoo.addons.sol_laboratory.constants.models import (
    MODEL_PARAMETER_GROUP,
    MODEL_RES_CONFIG_SETTINGS,
    MODEL_TEST_PARAMETER,
)
from odoo.addons.sol_onboarding.constants.models import (
    MODEL_ONBOARDING_RUN,
    MODEL_ONBOARDING_SOURCE,
    MODEL_ONBOARDING_STAGED_RECORD,
)
from odoo.addons.sol_onboarding.constants.onboarding import AI_KEY_PARAMETER, CRAWL_JOB, STAGED_KEPT, STAGED_SUPERSEDED
from odoo.addons.sol_onboarding.services.parameter_ai import AiUnavailable, refine_parameters
from odoo.addons.sol_onboarding.tests.onboarding_case import OnboardingCase

POST = "odoo.addons.sol_onboarding.services.parameter_ai.requests.post"
BATCH_ROWS = "odoo.addons.sol_onboarding.models.onboarding.onboarding_staged_record_scope_line.AI_BATCH_ROWS"
KEY = "sk-ant-test-key-1234"
FREEZING = "Determination of freezing point"
HYDROCARBONS = "Hydrocarbon Types"
FILE = "annex-table.pdf"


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
                {"key": key, "parameters": parameters} for key, parameters in answers if parameters is not None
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

    def assert_rules_kept(self, run):
        lines = run.staged_record_ids.filtered(
            lambda record: record.kind == "scope_line" and record.parameter_record_ids
        )
        self.assertTrue(lines)
        self.assertEqual({line.suggested_by for line in lines}, {"rules"})
        self.assertEqual(set(lines.parameter_record_ids.mapped("suggested_by")), {"rules"})

    def test_ai_names_replace_the_rules(self):
        self.set_key()
        group = self.env[MODEL_PARAMETER_GROUP].create({"name": "AI group"})
        self.env[MODEL_TEST_PARAMETER].create(
            {"name": "Octane number", "group_ids": group.ids, "main_group_id": group.id}
        )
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
        self.assertIn("AI suggestions: 2 scope lines", run.log or "")
        self.assertNotIn(KEY, run.log or "")
        # Rows the AI left out keep the rules' suggestion.
        others = run.staged_record_ids.filtered(
            lambda record: record.kind == "scope_line" and record.parameter_record_ids and record not in lines
        )
        self.assertEqual({line.suggested_by for line in others}, {"rules"})
        request = post.call_args_list[0]
        self.assertEqual(request.args, ("https://api.anthropic.com/v1/messages",))
        body, headers = request.kwargs["json"], request.kwargs["headers"]
        self.assertEqual(
            (body["model"], body["fallbacks"], headers["anthropic-version"], headers["x-api-key"]),
            ("claude-opus-5-5", "default", "2026-10-21", KEY),
        )
        sent = json.loads(body["messages"][0]["content"])
        self.assertIn("Octane number", sent["catalog"])
        # The two methods of the row share one row, sent once with the key of a line and what the rules suggested.
        [row] = [row for row in self.sent_rows(post) if row["test_en"] == FREEZING]
        self.assertIn(row["key"], lines.mapped("external_key"))
        self.assertEqual(row["rules"], named(("Freezing point", "Nhiệt độ kết tinh")))

    def test_no_key_no_call(self):
        post = self.post_with(AssertionError("no key, no call"))
        self.assertFalse(self.env["ir.config_parameter"].sudo().get_str(AI_KEY_PARAMETER))

        run = self.collect()

        post.assert_not_called()
        self.assert_rules_kept(run)
        self.assertNotIn("AI suggestions", run.log or "")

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
        rows = {(line.source_values["test_vi"], line.line_test_name, line.line_limit) for line in lines}
        sent = self.sent_rows(post)
        self.assertGreater(post.call_count, 1)
        self.assertLessEqual(max(len(self.rows_of(call.kwargs)) for call in post.call_args_list), 5)
        self.assertEqual(len(sent), len(rows))
        self.assertEqual({(row["test_vi"], row["test_en"], row["limit"]) for row in sent}, rows)
        self.assertLessEqual({row["key"] for row in sent}, set(lines.mapped("external_key")))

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
        answer = message([{"key": "a", "parameters": named(("pH", "Độ pH"), ("", "Nhiệt độ"), ("", ""))}])

        with patch(POST, return_value=answer):
            result = refine_parameters(KEY, rows, [])

        self.assertEqual(
            {key: [(name.name_en, name.name_vi) for name in names] for key, names in result.items()},
            {"a": [("pH", "Độ pH"), ("Nhiệt độ", "Nhiệt độ")]},
        )

    def test_settings_keep_the_key(self):
        self.env[MODEL_RES_CONFIG_SETTINGS].create({"onboarding_ai_api_key": KEY}).set_values()

        self.assertEqual(self.env[MODEL_RES_CONFIG_SETTINGS]._get_parameter("onboarding_ai_api_key"), KEY)
        self.assertEqual(self.env["ir.config_parameter"].sudo().get_str(AI_KEY_PARAMETER), KEY)
