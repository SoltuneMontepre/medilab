from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.sol_assistant.services.bedrock_client import REASON_BUSY, REASON_REFUSED, AssistantUnavailable
from odoo.addons.sol_assistant.services.turn import turn
from odoo.addons.sol_assistant.tests.assistant_case import AssistantCase, StubClient


class UnavailableOnceClient(StubClient):
    """Bedrock that does not answer the first call, for a reason, then answers as the script says."""

    def __init__(self, reason, *rounds):
        super().__init__(*rounds)
        self.reason = reason
        self.calls = 0

    def converse_stream(self, system, messages, operations, timeout):
        self.calls += 1
        if self.calls == 1:
            raise AssistantUnavailable(self.reason)
        yield from super().converse_stream(system, messages, operations, timeout)


@tagged("post_install", "-at_install")
class TurnRetryTest(AssistantCase):
    """A call Bedrock is too busy for, or too slow to answer, is made once more; any other failure is not."""

    def test_a_busy_model_is_asked_once_more(self):
        client = UnavailableOnceClient(REASON_BUSY)
        with patch.object(turn.time, "sleep") as paused:
            events, _conversation = self.run_turn(self.tester, client)
        # Only the first call went unanswered; every later call, the retry first, was answered.
        self.assertEqual(client.calls, len(client.requests) + 1)
        paused.assert_called_once()
        self.assertNotIn("error", [event["type"] for event in events])

    def test_a_refusal_is_not_asked_again(self):
        client = UnavailableOnceClient(REASON_REFUSED)
        with patch.object(turn.time, "sleep") as paused:
            events, _conversation = self.run_turn(self.tester, client)
        self.assertEqual(client.calls, 1)
        paused.assert_not_called()
        self.assertIn("error", [event["type"] for event in events])
