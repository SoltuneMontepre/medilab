"""What a booking can take before it is booked, read from the Book Machine dialog: who is authorized to test it in its
department, which machines are linked to its method, and each machine's earliest free start from Book Machine's own
preview. Nothing is worked out outside them and nothing is written."""

from odoo import fields
from odoo.tools.translate import LazyTranslate

from odoo.addons.sol_assistant.constants.operations import TIER_READ
from odoo.addons.sol_assistant.operations.bookings import CATEGORY, booking_of
from odoo.addons.sol_assistant.operations.planning_changes import planned_booking
from odoo.addons.sol_assistant.operations.sample_tests import local_utc, me
from odoo.addons.sol_assistant.services.confirmations import spoken_time
from odoo.addons.sol_assistant.services.operations import OperationRefused, assistant_operation
from odoo.addons.sol_assistant.services.times import required_datetime
from odoo.addons.sol_laboratory.constants.models import (
    MODEL_MACHINE,
    MODEL_MACHINE_BOOKING,
    MODEL_MACHINE_BOOKING_BOOK,
    MODEL_PERSON,
)
from odoo.addons.sol_laboratory.models.testing.machine_booking_book_preview import VERDICT_CONFLICT

_lt = LazyTranslate(__name__)

# The model methods and fields these operations rely on.
USES = [
    (MODEL_MACHINE_BOOKING_BOOK, "get_preview"),
    (MODEL_MACHINE_BOOKING_BOOK, "booking_id"),
    (MODEL_MACHINE_BOOKING_BOOK, "authorized_person_ids"),
    (MODEL_MACHINE_BOOKING_BOOK, "available_machine_ids"),
    (MODEL_MACHINE_BOOKING, "status"),
    (MODEL_MACHINE_BOOKING, "person_id"),
    (MODEL_MACHINE_BOOKING, "sample_test_id.due_date"),
]


def booking_and_scope(env, arguments):
    """The booking, and whether the person plans its department, so may see who else can take it; a tester reads only
    their own booking's machines and slots."""
    found = env[MODEL_MACHINE_BOOKING].sudo().browse(arguments["booking_id"]).exists()
    if found and found.person_id == me(env) and "person_id" not in arguments:
        return booking_of(env, arguments), False
    return planned_booking(env, arguments), True


def earliest(env, booking, machine, person, start):
    """Book Machine's verdict for the machine and tester from the start, and the earliest start it finds free."""
    preview = env[MODEL_MACHINE_BOOKING_BOOK].get_preview(
        booking.id, machine.id, person.id, fields.Datetime.to_string(start)
    )
    if not preview.get("start"):
        begin = end = ""
    elif preview["verdict"] != VERDICT_CONFLICT:
        begin, end = preview["start"], preview["end"]
    elif preview.get("earliest"):
        length = required_datetime(preview["end"]) - required_datetime(preview["start"])
        begin = preview["earliest"]
        end = fields.Datetime.to_string(required_datetime(begin) + length)
    else:
        begin = end = ""
    return {
        "machine": machine.display_name or "",
        "machine_id": machine.id or False,
        "free_from": begin and spoken_time(env, fields.Datetime.to_datetime(begin)),
        "until": end and spoken_time(env, fields.Datetime.to_datetime(end)),
        "slot": preview.get("message", ""),
        "approval": preview.get("approval", ""),
    }


@assistant_operation(
    "booking.options",
    "Before booking a test, read what the Book Machine dialog offers for it: who in its department is authorized to "
    "test it, which machines are linked to its method, and on each the earliest start free from the time the person "
    "gave, or from now, with Book Machine's verdict. A head of department or the Lab Head reads any booking of a "
    "department they plan and may name a tester; a tester reads their own booking's machines and slots.",
    {
        "type": "object",
        "properties": {
            "booking_id": {
                "type": "integer",
                "description": "The booking's id, from planning.queue, or booking.list for the person's own",
            },
            "person_id": {
                "type": "integer",
                "description": "The tester to check the slots for, from record.find; the booking's own tester when left "
                "out",
            },
            "start": {
                "type": "string",
                "description": "From when to look, YYYY-MM-DD HH:MM in the person's time zone; now when left out",
            },
        },
        "required": ["booking_id"],
        "additionalProperties": False,
    },
    TIER_READ,
    label=_lt("Reading who and which machines can take it"),
    done_label=_lt("Read who and which machines can take it"),
    records=lambda env, arguments, data: [env[MODEL_MACHINE_BOOKING].browse(data["id"])],
    category=CATEGORY,
)
def booking_options(env, arguments):
    booking, plans = booking_and_scope(env, arguments)
    if booking.status not in ("proposed", "scheduled"):
        raise OperationRefused(
            env._("%s is neither proposed nor scheduled; it is not booked again.", booking.display_name)
        )
    dialog = env[MODEL_MACHINE_BOOKING_BOOK].new({"booking_id": booking.id})
    person = booking.person_id
    if arguments.get("person_id"):
        person = env[MODEL_PERSON].browse(arguments["person_id"])
        if person not in dialog.authorized_person_ids._origin:
            raise OperationRefused(
                env._(
                    "That person is not authorized to test %(booking)s in its department; who is: %(people)s.",
                    booking=booking.display_name,
                    people=", ".join(dialog.authorized_person_ids._origin.mapped("name")) or env._("nobody yet"),
                )
            )
    start = local_utc(env, arguments["start"], env._("The start")) if arguments.get("start") else fields.Datetime.now()
    machines = dialog.available_machine_ids._origin or env[MODEL_MACHINE]
    slots = []
    if person:
        slots = [earliest(env, booking, machine, person, start) for machine in machines] or [
            earliest(env, booking, env[MODEL_MACHINE], person, start)
        ]
    return {
        "id": booking.id,
        "booking": booking.display_name,
        "due": booking.sample_test_id.due_date and spoken_time(env, booking.sample_test_id.due_date),
        "tester": person.name or "",
        "authorized": [{"id": item.id, "name": item.name} for item in dialog.authorized_person_ids._origin]
        if plans
        else [],
        "machines": [
            {"id": machine.id, "name": machine.display_name} for machine in dialog.available_machine_ids._origin
        ],
        "slots": slots,
        "note": "" if person else env._("Name a tester to see the earliest free starts."),
    }
