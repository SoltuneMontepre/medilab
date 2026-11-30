from odoo.tools import SQL

# The moves of open plan revisions leave the machine their booking holds; applying a move checks it.
OPEN_MOVE_STATUSES = ("proposed", "approved", "held_back", "conflict")


def migrate(cr, _version):
    cr.execute(
        SQL(
            "UPDATE medilab_plan_revision_move move SET previous_machine_id = booking.machine_id"
            " FROM medilab_machine_booking booking"
            " WHERE booking.id = move.booking_id AND move.previous_machine_id IS NULL AND move.status IN %s",
            OPEN_MOVE_STATUSES,
        )
    )
