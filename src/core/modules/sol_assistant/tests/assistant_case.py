import json
from datetime import timedelta

from odoo import fields
from odoo.tools import SQL

from odoo.addons.sol_assistant.constants.assistant import MODE_READ_ONLY
from odoo.addons.sol_assistant.constants.models import MODEL_ASSISTANT_CONVERSATION, MODEL_ASSISTANT_MESSAGE
from odoo.addons.sol_assistant.services.bedrock_client import STOP_CALLS
from odoo.addons.sol_assistant.services.turn import Turn
from odoo.addons.sol_laboratory.constants.models import MODEL_DEPARTMENT
from odoo.addons.sol_laboratory.tests.scheduling_case import SchedulingCase

NO_USAGE = {"input": 10, "cache_read": 0, "cache_write": 0, "output": 5}


class StubClient:
    """Bedrock as a script: each call of the model answers the next round of events, and every call is kept."""

    def __init__(self, *rounds):
        self.rounds = list(rounds)
        self.requests = []

    def converse_stream(self, system, messages, operations, timeout):
        self.requests.append({"system": system, "messages": messages, "operations": operations})
        yield from self.rounds.pop(0) if self.rounds else [{"text": "Done."}, {"stop": "end_turn"}]


def calling(*calls):
    """A round in which the model calls operations, given as (operation, arguments) pairs."""
    return [
        *(
            {"call": {"id": f"call-{index}", "operation": name, "arguments": arguments}}
            for index, (name, arguments) in enumerate(calls)
        ),
        {"stop": STOP_CALLS},
        {"usage": NO_USAGE},
    ]


class AssistantCase(SchedulingCase):
    """The scheduling laboratory, where a test of Analytical chemistry is booked today for its tester, with a tester
    of Chemistry and a person of Sales who does no testing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        now = fields.Datetime.now()
        cls.test.due_date = now + timedelta(days=30)
        cls.task = cls.testing_task(cls.test, assignee=cls.tester)
        cls.booking = cls.schedule(cls.test, cls.tester)[:1]
        # The booking is moved into today in the database, as the tester's working hours may be over by now.
        cls.env.cr.execute(
            SQL(
                "UPDATE %s SET starts_at = %s, ends_at = %s WHERE id = %s",
                SQL.identifier(cls.booking._table),
                now + timedelta(minutes=1),
                now + timedelta(minutes=2),
                cls.booking.id,
            )
        )
        cls.booking.invalidate_recordset()
        cls.grant(
            cls.chemist, "sample_test.read.all", "task.read.own_department", "machine_booking.read.own_department"
        )
        cls.sales = cls.create_person("Vo Thi Giang", cls.env[MODEL_DEPARTMENT].create({"name": "Sales"}), "giang.vo")

    def run_turn(self, person, client, text="What should I do?", mode=MODE_READ_ONLY):
        """The events of a turn of the person in a new conversation, and the conversation."""
        conversation = self.as_person(self.env[MODEL_ASSISTANT_CONVERSATION], person).create(
            {"title": "Check", "mode": mode}
        )
        user = person.user_id
        with self.registry_test_mode():
            events = list(Turn(self.registry, user.id, {"lang": "en_US"}, conversation.id, text, client=client).run())
        return events, conversation

    def answers(self, conversation):
        """The answers of the operations the turn ran, as JSON text."""
        messages = self.env[MODEL_ASSISTANT_MESSAGE].search([("conversation_id", "=", conversation.id)])
        return json.dumps([answer for message in messages for answer in message._answer_list()], default=str)
