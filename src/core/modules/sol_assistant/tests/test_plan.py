from odoo.tests import tagged

from odoo.addons.sol_assistant.constants.assistant import (
    ACTION_CANCELLED,
    ACTION_DONE,
    ACTION_PROPOSED,
    ACTION_REFUSED,
    ACTION_SKIPPED,
    MODE_ACT,
    MODE_ASK_FIRST,
    PLAN_LINES,
)
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_ACTION, MODEL_ASSISTANT_CONVERSATION
from odoo.addons.sol_assistant.constants.operations import TIER_CONFIRM, TIER_WRITE
from odoo.addons.sol_assistant.services import actions
from odoo.addons.sol_assistant.services import operations as registry
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.turn import Turn
from odoo.addons.sol_assistant.tests.assistant_case import AssistantCase, StubClient, calling
from odoo.addons.sol_laboratory.tests.scheduling_case import SchedulingCase

NOTE = "test.note"
# A change that affects someone else, named by a code rather than an id.
NOTICE = "test.notice"


def note_summary(env, arguments):
    return {"changes": [{"field": "Note", "before": None, "after": arguments.get("note", "")}]}


def note_confirmation(env, arguments, result):
    return "Kept the note."


def notice_run(env, arguments):
    return {"code": arguments["code"]}


def note_run(env, arguments):
    if arguments.get("refuse"):
        raise OperationRefused("This note cannot be kept.")
    return {"task_id": arguments["task_id"]}


@tagged("post_install", "-at_install")
class PlanTest(SchedulingCase):
    """A plan card of several changes: the changes that name a record of one not made are not attempted, every other
    one is made, and the person leaves out the changes they untick. It books nothing, so it needs no more of the
    scheduling laboratory than its people."""

    run_turn = AssistantCase.run_turn
    answers = AssistantCase.answers

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        assistant_operation(
            NOTE,
            "Keep a note on a task.",
            {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer"},
                    "note": {"type": "string"},
                    "refuse": {"type": "boolean"},
                },
                "required": ["task_id"],
            },
            TIER_WRITE,
            category="tasks",
            summary=note_summary,
            confirmation=note_confirmation,
        )(note_run)
        assistant_operation(
            NOTICE,
            "Send a notice about a document.",
            {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]},
            TIER_CONFIRM,
            category="tasks",
            summary=note_summary,
            confirmation=note_confirmation,
        )(notice_run)
        cls.addClassCleanup(cls.forget_note)

    @staticmethod
    def forget_note():
        registry._OPERATIONS.pop(NOTE, None)
        registry._OPERATIONS.pop(NOTICE, None)
        registry.declared_operations.cache_clear()

    def conversation(self):
        return self.as_person(self.env[MODEL_ASSISTANT_CONVERSATION], self.tester).create(
            {"title": "Plan", "mode": MODE_ASK_FIRST}
        )

    def plan(self, *notes):
        """A plan card of notes, each given as its arguments, in the order the model called them."""
        conversation = self.conversation()
        made = self.env[MODEL_ASSISTANT_ACTION].sudo()
        for index, arguments in enumerate(notes):
            made |= made.create(
                {
                    "conversation_id": conversation.id,
                    "user_id": self.tester.user_id.id,
                    "operation": NOTE,
                    "arguments": arguments,
                    "arguments_hash": actions.arguments_hash(arguments),
                    "summary": actions.as_json(note_summary(self.env, arguments)),
                    "mode": MODE_ASK_FIRST,
                    "key": f"note-{conversation.id}-{index}",
                }
            )
        actions.linked(self.env, made.ids)
        return made

    def do_it(self, plan, chosen=None):
        """The events of Do it on the plan's card, with the changes kept ticked."""
        with self.registry_test_mode():
            turn = Turn(
                self.registry,
                self.tester.user_id.id,
                {"lang": "en_US"},
                plan[:1].conversation_id.id,
                "",
                client=StubClient(),
                action_id=plan[:1].id,
                chosen=chosen,
            )
            events = list(turn.run())
        plan.invalidate_recordset()
        return events

    def test_a_change_depends_on_an_earlier_one_naming_its_record(self):
        plan = self.plan({"task_id": 1}, {"task_id": 2}, {"task_id": 1, "note": "Again"})
        self.assertEqual(actions.dependencies(plan), [set(), set(), {0}])
        card = actions.action_values(self.env, plan[:1])
        self.assertEqual([line["after"] for line in card["actions"]], [[], [], [0]])

    def test_a_refused_change_skips_only_the_changes_naming_its_record(self):
        plan = self.plan({"task_id": 1, "refuse": True}, {"task_id": 1, "note": "Then"}, {"task_id": 2})
        self.do_it(plan)
        self.assertEqual(plan.mapped("state"), [ACTION_REFUSED, ACTION_SKIPPED, ACTION_DONE])
        self.assertEqual(actions.plan_state(plan), ACTION_REFUSED)

    def test_a_change_left_out_is_cancelled_and_its_dependents_not_attempted(self):
        plan = self.plan({"task_id": 1}, {"task_id": 1, "note": "Then"}, {"task_id": 2})
        self.do_it(plan, chosen=plan[1:].ids)
        self.assertEqual(plan.mapped("state"), [ACTION_CANCELLED, ACTION_SKIPPED, ACTION_DONE])
        self.assertEqual(actions.plan_state(plan), ACTION_DONE)

    def test_do_it_with_no_change_ticked_makes_nothing(self):
        plan = self.plan({"task_id": 1}, {"task_id": 2})
        events = self.do_it(plan, chosen=[])
        self.assertIn("error", [event["type"] for event in events])
        self.assertEqual(plan.mapped("state"), [ACTION_PROPOSED, ACTION_PROPOSED])

    def test_a_round_shows_at_most_twenty_changes(self):
        client = StubClient(calling(*((NOTE, {"task_id": index + 1}) for index in range(PLAN_LINES + 1))))
        _events, conversation = self.run_turn(self.tester, client, "Note every task.", MODE_ASK_FIRST)
        kept = self.env[MODEL_ASSISTANT_ACTION].sudo().search([("conversation_id", "=", conversation.id)])
        self.assertEqual(len(kept), PLAN_LINES)
        self.assertEqual(len(actions.plan_of(kept.filtered(lambda action: not action.plan_id))), PLAN_LINES)
        self.assertIn(f"At most {PLAN_LINES} changes", self.answers(conversation))

    def test_act_makes_a_change_that_affects_someone_else_at_once(self):
        self.assertEqual(self.notice_states(MODE_ACT), [ACTION_DONE])

    def test_ask_first_shows_a_change_that_affects_someone_else_on_its_card(self):
        self.assertEqual(self.notice_states(MODE_ASK_FIRST), [ACTION_PROPOSED])

    def notice_states(self, mode):
        client = StubClient(calling((NOTICE, {"code": "S00003"})))
        _events, conversation = self.run_turn(self.tester, client, "Send a notice about S00003.", mode)
        return (
            self.env[MODEL_ASSISTANT_ACTION].sudo().search([("conversation_id", "=", conversation.id)]).mapped("state")
        )
