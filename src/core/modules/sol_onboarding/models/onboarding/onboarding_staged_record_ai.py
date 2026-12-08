import logging
from time import monotonic
from typing import TYPE_CHECKING

from odoo import api, models
from odoo.fields import Command

from odoo.addons.sol_laboratory.constants.models import MODEL_TEST_PARAMETER
from odoo.addons.sol_onboarding.constants.models import MODEL_ASSISTANT_ANSWER, MODEL_ONBOARDING_STAGED_RECORD
from odoo.addons.sol_onboarding.constants.onboarding import (
    ACTION_CREATE,
    AI_BATCH_ROWS,
    AI_CATALOG_SIZE,
    AI_PAGE_SECONDS,
    AI_TIMEOUT_SECONDS,
    KIND_SCOPE_LINE,
    KIND_TEST_PARAMETER,
    STAGED_ACCEPTED,
    STAGED_REJECTED,
    STAGED_SUPERSEDED,
    STAGED_TO_REVIEW,
    SUGGESTED_AI,
    SUGGESTED_RULES,
)
from odoo.addons.sol_onboarding.services.adapters.base import StagedValues
from odoo.addons.sol_onboarding.services.parameter_ai import AiUnavailable, refine_parameters
from odoo.addons.sol_onboarding.services.parameter_rules import ParameterName

if TYPE_CHECKING:
    from medilab_model_types import Model_medilab_onboarding_staged_record as OnboardingStagedRecordAiBase
else:
    OnboardingStagedRecordAiBase = object

_logger = logging.getLogger(__name__)

# States of a scope line that still name the parameters of its row.
LIVE_STATES = (STAGED_TO_REVIEW, STAGED_ACCEPTED)


# Bản Ghi Chờ Duyệt: the parameters of scope lines that the assistant's model suggests.
class OnboardingStagedRecordAi(models.Model, OnboardingStagedRecordAiBase):
    _inherit = MODEL_ONBOARDING_STAGED_RECORD

    @api.model
    def _ai_assistant(self):
        """The Assistant module's model that answers outside a conversation, or None while the Assistant is not
        installed or not set up: the lines then keep the rules' suggestions and nothing is sent."""
        if MODEL_ASSISTANT_ANSWER not in self.env:
            return None
        assistant = self.env[MODEL_ASSISTANT_ANSWER]
        return assistant if assistant._available() else None

    def _ask_ai(self) -> tuple[list, str]:
        """Ask the assistant's model about the rows of these scope lines, batch by batch, and return its answers, each
        as (batch, the parameters and reason it gives by row key), with why it stopped, empty when it answered every
        batch. The calls take at most the time the AI gets for a page, each waiting only what is left of it, and hold
        no lock."""
        assistant = self._ai_assistant()
        if assistant is None:
            return [], "not set up"
        rows = self._ai_rows()
        english = self.env[MODEL_TEST_PARAMETER].sudo().with_context(lang="en_US")
        catalog = [name for name in english.search([], order="name", limit=AI_CATALOG_SIZE).mapped("name") if name]
        deadline = monotonic() + AI_PAGE_SECONDS
        answers = []
        for start in range(0, len(rows), AI_BATCH_ROWS):
            remaining = deadline - monotonic()
            if remaining <= 0:
                return answers, "time limit"
            batch = rows[start : start + AI_BATCH_ROWS]
            try:
                answered = refine_parameters(
                    assistant._structured,
                    [row for row, _group in batch],
                    catalog,
                    timeout=min(AI_TIMEOUT_SECONDS, remaining),
                )
            except AiUnavailable as error:
                return answers, str(error)
            answers.append((batch, answered))
        return answers, ""

    def _apply_ai(self, answers: list, reason: str) -> dict:
        """Apply the answers _ask_ai gave for these scope lines and return what the run's log says of it: the lines
        refined and, when the AI stopped, why. A line the AI gives no parameters for keeps the rules' ones, and so do the
        lines of every batch it was not asked for or whose answer could not be used."""
        refined = 0
        for batch, answered in answers:
            try:
                # A batch whose answer cannot be applied is undone as a whole, so its lines keep the rules' ones.
                with self.env.cr.savepoint():
                    refined += self._apply_ai_answer(batch, answered)
            except Exception as error:  # the answer is untrusted text; whatever it breaks must not end the run
                _logger.warning("The AI's suggestions could not be applied: %s", type(error).__name__, exc_info=True)
                reason = "answer not applied"
                break
        notes = {}
        if refined or not reason:
            notes["ai_lines"] = refined
        if reason:
            notes["ai_unavailable"] = reason
        return notes

    def _ai_lines(self):
        """The scope lines among these records that the AI may refine: not one whose key an earlier line had, since a
        line that supersedes another takes over the picks the administrator made on it, and the review wins."""
        lines = self.sudo().filtered(lambda record: record.kind == KIND_SCOPE_LINE)
        if not lines:
            return lines
        earlier = lines.search(
            [
                ("kind", "=", KIND_SCOPE_LINE),
                ("state", "=", STAGED_SUPERSEDED),
                ("external_key", "in", lines.mapped("external_key")),
            ]
        )
        taken = {(old.source_id.id, old.external_key) for old in earlier}
        return lines.filtered(lambda line: (line.source_id.id, line.external_key) not in taken)

    def _ai_rows(self) -> list:
        """The rows the AI is asked about, each as (row, lines it covers). The lines of a row with several methods
        share its parameters, so the row is asked once, by the key of the first of them."""
        groups = {}
        for line in self:
            values = line._effective_values()
            content = (values.get("test_vi", ""), values.get("test_name", ""), values.get("limit", ""))
            groups[content] = groups.get(content, self.browse()) | line
        return [
            (
                {
                    "key": group[0].external_key,
                    "test_vi": test_vi,
                    "test_en": test_en,
                    "limit": limit,
                    "rules": [
                        {"name_en": names.get("name", ""), "name_vi": names.get("name_vi", "")}
                        for names in (parameter._effective_values() for parameter in group[0].parameter_record_ids)
                    ],
                },
                group,
            )
            for (test_vi, test_en, limit), group in groups.items()
        ]

    def _apply_ai_answer(self, batch: list, answered: dict) -> int:
        """Give the lines of each row of the batch the parameters the AI named for it and return how many lines that
        refined. The parameters the rules staged for those lines that no line names any more are rejected, so that
        accepting every staged record does not put them into Laboratory."""
        named = [(group, answer) for row, group in batch if (answer := answered.get(row["key"])) and answer.parameters]
        refined = self.browse().concat(group for group, _answer in named)
        replaced = refined.parameter_record_ids.filtered(
            lambda parameter: (
                parameter.suggested_by == SUGGESTED_RULES
                and parameter.state == STAGED_TO_REVIEW
                and parameter.snapshot_id in refined.snapshot_id
            )
        )
        parameters_by_key, count = {}, 0
        for group, answer in named:
            parameters = self.browse()
            for name in answer.parameters:
                key = name.name_en.lower()
                # The first row to name a parameter sets its names; the others share it.
                if key not in parameters_by_key:
                    parameters_by_key[key] = group[0]._ai_parameter(name, refined)
                parameters |= parameters_by_key[key]
            if parameters:
                note = f"AI: {answer.reason}" if answer.reason else "AI"
                group.write(
                    {
                        "parameter_record_ids": [Command.set(parameters.ids)],
                        "suggested_by": SUGGESTED_AI,
                        "suggestion_note": note,
                    }
                )
                count += len(group)
        if replaced:
            linked = self.search(
                [
                    ("kind", "=", KIND_SCOPE_LINE),
                    ("state", "in", LIVE_STATES),
                    ("parameter_record_ids", "in", replaced.ids),
                ]
            ).parameter_record_ids
            (replaced - linked).write(
                {"state": STAGED_REJECTED, "reject_reason": self.env._("Replaced by the AI's suggestion.")}
            )
        return count

    def _ai_parameter(self, name: ParameterName, refined):
        """The staged test parameter of a name the AI gave this scope line, `refined` being the lines the AI gives
        parameters now. The rules' parameter of the same key staged from the same page takes the AI's names and origin
        when only refined lines name it; when other lines name it too, it stays as it is and the AI's is staged beside
        it. A parameter another page or run staged is used as it is."""
        self.ensure_one()
        key = name.name_en.lower()
        values = {"name": name.name_en, "name_vi": name.name_vi}
        staged = self._resolve_need(KIND_TEST_PARAMETER, key)
        if not staged:
            item = StagedValues(KIND_TEST_PARAMETER, key, values, self.lang or "en_US", suggested_by=SUGGESTED_AI)
            return self._stage(self.snapshot_id, [item])
        if staged.snapshot_id != self.snapshot_id or staged.state != STAGED_TO_REVIEW:
            return staged
        naming = self.search(
            [("kind", "=", KIND_SCOPE_LINE), ("state", "in", LIVE_STATES), ("parameter_record_ids", "in", staged.ids)]
        )
        if naming <= refined:
            staged.write({"source_values": values, "suggested_by": SUGGESTED_AI})
            staged._match()
            return staged
        if staged._source_dict() == values:
            return staged
        beside = self.create(
            {
                "kind": KIND_TEST_PARAMETER,
                "source_id": self.source_id.id,
                "run_id": self.run_id.id,
                "snapshot_id": self.snapshot_id.id,
                "external_key": key,
                "checksum": self._checksum(values),
                "source_values": values,
                "lang": self.lang,
                "action": ACTION_CREATE,
                "suggested_by": SUGGESTED_AI,
            }
        )
        beside._match()
        return beside
