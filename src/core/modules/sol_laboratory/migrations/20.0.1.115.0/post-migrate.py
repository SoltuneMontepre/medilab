import logging

from odoo import api
from odoo.api import SUPERUSER_ID

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING, MODEL_TEST_RESULT

_logger = logging.getLogger(__name__)


def _starts_after_entry(result):
    started, entered = result.started_at, result.entered_at
    return bool(started and entered and started > entered)


def migrate(cr, _version):
    # A result entered before its booking's slot began took the slot's later start, and the finished booking kept its
    # tester's event at that slot. The events are dropped, and the unsigned results start again from their entry; a
    # signed result refuses changes, so it is corrected only through a change request.
    env = api.Environment(cr, SUPERUSER_ID, {})
    bookings = env[MODEL_MACHINE_BOOKING].search(
        [("status", "=", "done"), ("finished_at", "!=", False), ("calendar_event_id", "!=", False)]
    )
    for booking in bookings:
        booking._release_event()
    results = (
        env[MODEL_TEST_RESULT]
        .search([("booking_id", "!=", False), ("started_at", "!=", False)])
        .filtered(_starts_after_entry)
    )
    signed = results.filtered(lambda result: result._approval_has_standing())
    unsigned = results - signed
    env.add_to_compute(unsigned._fields["started_at"], unsigned)
    unsigned.flush_recordset(["started_at"])
    if signed:
        _logger.warning(
            "Signed results %s start after their entry and stay as they are until a change request corrects them.",
            ", ".join(str(result.id) for result in signed),
        )
