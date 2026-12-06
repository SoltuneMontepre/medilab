from datetime import timedelta

from odoo import fields
from odoo.exceptions import UserError

from odoo.addons.sol_laboratory.constants.models import MODEL_MACHINE_BOOKING

MOVE_REASON = "Sáng hôm đó tôi tham gia đánh giá tay nghề nội bộ, xin dời sang ca sau."
REFUSAL_REASON = "Ca đề nghị trùng lịch hiệu chuẩn máy AAS; giữ nguyên lịch đã đặt."


def seed_move_requests(env):
    """demo.tester asks the Lab Head to move a reserved booking to the earliest free slot from the day after tomorrow,
    so it waits in the Lab Head's requests; another of their reserved bookings shows the Lab Head's refusal of an
    earlier move."""
    bookings = _reserved(env)
    if any(booking.move_reason or booking.move_refusal_reason for booking in bookings):
        return
    waiting = next((booking for booking in bookings if _ask(env, booking)), None)
    refused = (bookings - waiting)[:1] if waiting else bookings[:1]
    refused._set({"move_reason": MOVE_REASON, "move_refusal_reason": REFUSAL_REASON})


def _reserved(env):
    """demo.tester's reserved bookings still to start, the seeded room and OverTime bookings first."""
    preferred = env.ref("sol_demo.demo_machine_booking_lead_room_booked") | env.ref(
        "sol_demo.demo_machine_booking_lead_overtime"
    )
    others = env[MODEL_MACHINE_BOOKING].search(
        [
            ("person_id", "=", env.ref("sol_demo.demo_person_tester").id),
            ("status", "=", "scheduled"),
            ("starts_at", ">", fields.Datetime.now()),
        ],
        order="starts_at",
    )
    return (preferred | others).filtered(
        lambda booking: booking.status == "scheduled" and booking.starts_at > fields.Datetime.now()
    )


def _ask(env, booking):
    """Ask to move the booking to its earliest free slot from the day after tomorrow, if that slot passes the checks."""
    start = _free_start(env, booking)
    if not start:
        return False
    try:
        with env.cr.savepoint():
            booking._request_move(start, booking.machine_id, MOVE_REASON)
    except UserError:
        return False
    return True


def _free_start(env, booking):
    """The earliest start from the day after tomorrow where the booking's tester, machine and rooms are free."""
    bookings = env[MODEL_MACHINE_BOOKING]
    way = booking._proposed_way()
    after = fields.Datetime.now() + timedelta(days=2)
    pinned = bookings.search(
        [("department_id", "=", booking.department_id.id), ("status", "=", "proposed"), ("is_pinned", "=", True)]
    )
    return bookings._free_slot(
        booking.machine_id,
        booking.ends_at - booking.starts_at,
        booking.person_id,
        after + timedelta(days=14),
        after,
        booking,
        rooms=bookings._room_steps(way),
        way=way,
        sample=booking.sample_test_id.sample_id,
        planned=pinned,
    )
